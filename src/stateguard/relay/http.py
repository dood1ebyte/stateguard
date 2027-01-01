"""
StateGuard relay for MCP over Streamable HTTP.

    python examples/mcp/http_proxy.py --listen 127.0.0.1:8800 --retry auto \\
        --effects effects.json -- http://127.0.0.1:9000/mcp

The client talks to ``http://127.0.0.1:8800/mcp``; the relay talks to the
server at the URL after ``--``. It applies the stdio relay's outcome rules
(``examples/mcp/stdio_proxy.py``) to the HTTP transport: an answer the server
gave reaches the client unchanged, a request that provably never reached the
server is sent again, and a request that may have executed is never sent
again unless that is safe (a declared read, or a call with an idempotency key
the server honours). Otherwise the client is told, in a JSON-RPC error, that
the outcome is unknown -- never a manufactured success.

What the relay does on each failure of a client request
--------------------------------------------------------
``not sent`` -- the connection to the server could not be opened (refused,
    connect timeout, no free connection). Nothing reached the server, so the
    request is sent again, for up to ``--connect-retry`` seconds (a server
    restarting), whatever the method. Then the client is told "not sent; it
    did not execute".
``session lost`` -- the server answers 404 to a request carrying its session
    id (handshake protocol revisions). The specification requires that for a
    session the server no longer has, so the request was not processed. The
    relay opens a new session with the server, replaying the client's
    ``initialize`` and ``notifications/initialized``, and sends the request
    on it. The client keeps the session id the relay gave it. Some servers
    answer 400 instead (the TypeScript SDK's own example server does, before
    any dispatch); a 400 whose body is a JSON-RPC error naming the session is
    treated the same way, and logged ``session_lost_400``.
``stream cut`` -- the server's event stream for the request ended before its
    answer. If the events carried ids, the relay resumes the stream
    (``GET`` with ``Last-Event-ID``): the server replays the events after that
    id, the answer included, and nothing is executed again. Otherwise, or if
    resuming fails, the outcome is unknown.
``outcome unknown`` -- the connection broke after the request was sent, or
    the server answered 5xx. For ``tools/call`` the decision is
    ``stateguard.adapters.mcp.effects.decide_retry``, as in the stdio relay:
    resent once only for a tool the operator declared ``read_only`` (or, with
    ``--trust-read-only-hints``, one the server annotates ``readOnlyHint``),
    or a tool whose listing advertises the idempotency-key contract (the
    resend carries the same key). Other client requests that change nothing
    (``tools/list``, ``resources/read``, ``ping``, ...) are requested again.
    Everything else is answered "outcome unknown".

Idempotency keys (``--retry auto``; ``--no-idempotency-keys`` turns them off):
a tool whose ``tools/list`` entry carries ``_meta``
``io.stateguard/idempotency: {"version": 1}`` gets a key
(``io.stateguard/idempotencyKey`` in ``params._meta``) on every call, unless
the client sent its own; ``stateguard.adapters.mcp.inject`` gives an
unmodified Python server that contract, the TypeScript preload a TypeScript
one. The relay learns listings from the ``tools/list`` answers passing
through it.

``--passthrough`` forwards everything and decides nothing (a baseline): no
keys, no resends, no re-initialized sessions. Failures reach the client as
the transport produced them.

Ids. Every attempt goes to the server under an id of the relay's own, so a
resend never reuses an id the server may still be working on; answers (and
the client's ``notifications/cancelled``) are mapped back. Requests the
server sends inside a response stream, and the client's answers to them,
pass through unchanged.

``deadline`` (``--call-deadline SECONDS``, default 30; 0 turns it off; with
    ``--retry auto``) -- a request the relay could send again without risk (a
    declared read, a request that changes nothing, a keyed call) that has no
    answer in time is sent once more, the first attempt left open; the first
    answer that settles it wins. The deadline is when to try again, never a
    point at which a call still running is answered as failed: a keyed resend
    answered "still running" waits for the original; one answered "in doubt"
    waits one more deadline for it. No other request gets a deadline: cutting
    a slow mutation short could only turn its success into a failure. Such
    raced requests are answered as one JSON message (progress events are
    dropped). When the original answers first, the call was slow, not
    faulted: its ``invocation`` record says ``answered``, with
    ``deadline_resends``.

Calls are checked against the server's schemas
--------------------------------------------
As in the stdio relay, each ``tools/call`` is validated against the tool's
definition from the server's last complete ``tools/list``, through
``stateguard.adapters.mcp.ToolRegistry``. In auto mode (the default) a
drifted call is repaired where that is safe, and refused or escalated where it
is not -- the client gets the relay's ``isError`` result, and the server never
sees the call; ``--shadow`` only logs what auto mode would do. The relay
changes or refuses a call only on a listing requested after the call arrived:
it lists the tools again on the call's session first (``--no-listing-refresh``
turns that off), and forwards the call unchanged if it cannot. A tool the
relay has no definition for is forwarded unvalidated.

Idle connections. A server closes a kept-alive connection after its own idle timeout
(uvicorn and Node: 5 s, gunicorn: 2 s). A request written to such a connection as the server
closes it is lost unread, and the relay cannot tell that from a crash after execution: for an
unkeyed write it is "outcome unknown". The relay therefore reuses an idle connection for at
most ``--pool-idle-timeout`` seconds (default 1), below those timeouts, where httpx's own
default (5 s) equals two of them.

Limits. One server per relay. A request without a deadline waits for the
server until ``--upstream-timeout``. No recording, no reconciliation probes. A client
resuming a response stream itself (``Last-Event-ID`` on its own ``GET``) sees
the relay's attempt ids in replayed answers; the relay resumes the streams of
its own attempts. The relay holds its
session table in memory: if the relay itself restarts, clients get 404 and
open new sessions, as the specification has them do. A server that answers
404 for any other reason than a lost session would be re-initialized once per
request, then its 404 delivered.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import itertools
import json
import math
import secrets
import signal
import sys
import threading
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, TypeVar

import anyio
import httpx2
import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response, StreamingResponse
from starlette.routing import Route

from stateguard import ContractGuard
from stateguard.adapters.mcp import (
    MalformedMessageError,
    ToolCallRequest,
    ToolListAccumulator,
    ToolNotFoundError,
    ToolRegistry,
    ToolSchemaUnusableError,
    classify_response,
    forward_message,
    refusal_response,
)
from stateguard.adapters.mcp.effects import (
    DEFAULT_MAX_ATTEMPTS,
    Effect,
    EffectPolicy,
    Observed,
    decide_retry,
)
from stateguard.adapters.mcp.failures import INTERNAL_ERROR_CODE
from stateguard.adapters.mcp.hold_record import HoldRecordError
from stateguard.adapters.mcp.idempotency import (
    IDEMPOTENCY_KEY,
    new_key,
    tool_supports_keys,
    with_key,
)
from stateguard.adapters.mcp.incidence import (
    EXECUTION_STATE,
    IDEMPOTENCY_OUTCOME,
    INVOCATION_EVENT,
    INVOCATION_OPEN_EVENT,
    resolution,
    with_faults,
)
from stateguard.adapters.mcp.jsonrpc import (
    INVALID_PARAMS,
    asks_client,
    intervenes,
    is_conformant_response,
    proposal,
)
from stateguard.adapters.mcp.ledger import ExecutionState, Invocation
from stateguard.adapters.mcp.lost_reply import lost_reply
from stateguard.adapters.mcp.recording import Direction, Provenance, Recorder, RedactionPolicy
from stateguard.adapters.mcp.recording import RedactionMode as RecordRedaction
from stateguard.adapters.mcp.resend_guard import (
    HELD_AS,
    ResendGuard,
    held_response,
    resend_ignore_paths,
    resend_keys,
    with_doubt,
    with_note,
)
from stateguard.core.models.config import GuardConfig, RepairMode
from stateguard.memory import open_record

SESSION_HEADER = "mcp-session-id"
LAST_EVENT_ID = "last-event-id"
#: An answered event stream is read to its end in the background, so its connection is reused,
#: for at most this long and this much (S4.4); past either it is closed, as before.
DRAIN_SECONDS = 2.0
DRAIN_BYTES = 64 * 1024
UNKNOWN_OUTCOME_CODE = -32000
UNKNOWN_OUTCOME_KEY = "io.stateguard/executionState"
#: The idempotency contract's "nothing executed now" errors (stateguard.adapters.mcp.idempotency).
IN_DOUBT_CODE, IN_PROGRESS_CODE = -32010, -32011
#: Client requests that change nothing on the server: requesting them again is safe.
SAFE_METHODS = frozenset(
    {
        "ping",
        "tools/list",
        "resources/list",
        "resources/templates/list",
        "resources/read",
        "prompts/list",
        "prompts/get",
        "completion/complete",
        "server/discover",
    }
)
#: Headers that describe one hop, never forwarded.
HOP = frozenset(
    {
        "host",
        "content-length",
        "connection",
        "keep-alive",
        "transfer-encoding",
        "te",
        "trailer",
        "upgrade",
        "proxy-connection",
        "accept-encoding",
        SESSION_HEADER,
        LAST_EVENT_ID,
    }
)


def unknown_outcome_response(identifier: Any, reason: str) -> dict[str, Any]:
    """The relay's answer for a request whose outcome it cannot know (as the stdio relay's)."""
    why = {
        "transport_closed": "the connection to the MCP server broke before it answered",
        "deadline": "the MCP server did not answer within the relay's deadline",
        "server_error": "the MCP server answered with an HTTP server error",
        "stream_cut": "the MCP server's event stream ended before its answer",
        "in_doubt": "an earlier attempt's outcome is unknown, and the last attempt was answered "
        "with an internal error, which does not show that the earlier one did not run",
        "in_doubt_not_sent": "an earlier attempt's outcome is unknown, and the last attempt was "
        "not sent (or its session was lost), which does not show that the earlier one did not run",
    }.get(reason, "the relay cannot determine the outcome")
    return {
        "jsonrpc": "2.0",
        "id": identifier,
        "error": {
            "code": UNKNOWN_OUTCOME_CODE,
            "message": (
                f"Outcome unknown: {why}. The request may or may not have been executed; "
                "do not retry it unless it is safe to run twice."
            ),
            "data": {UNKNOWN_OUTCOME_KEY: "unknown", "io.stateguard/reason": reason},
        },
    }


def not_sent_response(identifier: Any) -> dict[str, Any]:
    """The relay's answer for a request that never reached the server: it did not execute."""
    return {
        "jsonrpc": "2.0",
        "id": identifier,
        "error": {
            "code": UNKNOWN_OUTCOME_CODE,
            "message": (
                "MCP server unavailable: the request was not sent and did not execute. "
                "It is safe to send again once the server is back."
            ),
            "data": {UNKNOWN_OUTCOME_KEY: "not_sent"},
        },
    }


def says_session_unknown(body: bytes) -> bool:
    """
    A 400 body that is a JSON-RPC error naming the session ("Bad Request: No
    valid session ID provided"): a server rejecting the session before any
    dispatch, where the specification would answer 404.
    """
    try:
        message = json.loads(body)
    except ValueError:
        return False
    error = message.get("error") if isinstance(message, dict) else None
    text = error.get("message") if isinstance(error, dict) else None
    return isinstance(text, str) and "session" in text.lower()


def _sse_data(text: str) -> list[str]:
    """The data of each event in a whole event-stream body (for the recording)."""
    out: list[str] = []
    data: list[str] = []
    for line in [*text.splitlines(), ""]:
        if line == "":
            if data:
                out.append("\n".join(data))
            data = []
            continue
        name, _, value = line.partition(":")
        if name == "data":
            data.append(value[1:] if value.startswith(" ") else value)
    return out


def sse(message: dict[str, Any]) -> bytes:
    return f"event: message\ndata: {json.dumps(message)}\n\n".encode()


async def sse_events(lines: AsyncIterator[str]) -> AsyncIterator[tuple[str | None, str]]:
    """
    ``(id, data)`` of each ``message`` event in an event stream, and of each
    event that only carries an id (a priming event: data ``""``), so that a
    reader always knows the last event id it received.
    """
    event_id: str | None = None
    kind = "message"
    data: list[str] = []
    async for line in lines:
        if line == "":
            if (data and kind == "message") or event_id is not None:
                yield event_id, "\n".join(data) if kind == "message" else ""
            event_id, kind, data = None, "message", []
            continue
        name, _, value = line.partition(":")
        value = value[1:] if value.startswith(" ") else value
        if name == "data":
            data.append(value)
        elif name == "id":
            event_id = value
        elif name == "event":
            kind = value
    if (data and kind == "message") or event_id is not None:
        yield event_id, "\n".join(data) if kind == "message" else ""


@dataclass
class Session:
    """One client session, and the server session it is relayed to."""

    client_id: str
    upstream_id: str | None
    initialize: dict[str, Any]
    headers: dict[str, str]
    lock: anyio.Lock = field(default_factory=anyio.Lock)
    initialized: bool = False


@dataclass
class Attempt:
    """How one attempt of a request ended."""

    kind: str  # answer | not_sent | session_lost | unknown | passthrough
    message: dict[str, Any] | None = None
    reason: str = ""
    response: httpx2.Response | None = None
    body: bytes = b""
    #: The id this attempt was sent under (an answer arrives with it).
    upstream_id: str = ""


class Relay:
    def __init__(self, args: argparse.Namespace) -> None:
        self.upstream: str = args.upstream
        #: Background reads of answered event streams (``_drain_later``), held until done.
        self._drains: set[asyncio.Task[None]] = set()
        self.passthrough: bool = args.passthrough
        self.retry: str = "off" if args.passthrough else args.retry
        self.keys: bool = self.retry == "auto" and not args.no_idempotency_keys
        self.effects = EffectPolicy.from_file(args.effects) if args.effects else EffectPolicy()
        #: --hold-resends: a client's identical re-send of a declared non_idempotent call that
        #: may already have run is answered "not sent" (stateguard.adapters.mcp.resend_guard).
        #: Across sessions: a retry on a new session is held like one on the same session.
        self.resend_guard: ResendGuard | None = None
        self.held_as: str = getattr(args, "held_as", HELD_AS[0])  # --held-as: its form
        #: (the client's session or None, a request's id) -> the guard's record of that call,
        #: while it runs: where the client's notifications/cancelled finds it.
        self._guarded: dict[tuple[str | None, str], Invocation] = {}
        if getattr(args, "hold_resends", None) is not None and not args.passthrough:
            guarded = self.effects.tools_declared(Effect.NON_IDEMPOTENT)
            ignore = resend_ignore_paths(args.effects) if args.effects else {}
            # Not in shadow: a key it only would have used must not be recorded.
            record_path = None if args.shadow else getattr(args, "hold_record", None)
            self.resend_guard = ResendGuard(
                {name: ignore.get(name, ()) for name in guarded},
                args.hold_resends,
                keys=resend_keys(args.effects) if args.effects else {},
                record=open_record(record_path, args.hold_resends, [args.upstream])
                if record_path
                else None,
            )
            self.resend_guard.on_record_error = lambda exc: self.log(
                "hold_record_failed", category="D", error=repr(exc)
            )
        self.trust_read_only_hints: bool = args.trust_read_only_hints
        self.connect_retry: float = args.connect_retry
        #: Seconds before a resend after the connection broke: a server that just crashed may
        #: still accept a connection for a moment and reset it, which would spend an attempt.
        self.resend_backoff: float = args.resend_backoff
        #: Off (None) at 0; the default is 30 s (see the module docstring).
        self.deadline: float | None = args.call_deadline if args.call_deadline else None
        self.sessions: dict[str, Session] = {}
        mode = RepairMode.SHADOW if args.shadow else RepairMode.AUTO
        #: The server's tools, from complete tools/list answers: what calls are checked against.
        self.registry = ToolRegistry(ContractGuard.with_mcp(config=GuardConfig(mode=mode)))
        self.shadow: bool = args.shadow
        self.refresh: bool = not args.no_listing_refresh
        self._lists = ToolListAccumulator()
        #: (the client's session or None, a request's id) -> the live requests with that id,
        #: each by its token -> the ids of its attempts (where a cancellation goes).
        self._live: dict[tuple[str | None, str], dict[int, list[str]]] = {}
        self._tokens = itertools.count(1)
        self.tools: dict[str, dict[str, Any]] = {}
        self._ids = itertools.count(1)
        self._audit_lock = threading.Lock()
        self._audit = open(args.audit, "a", encoding="utf-8") if args.audit else None  # noqa: SIM115
        #: A redacted recording (``--record``), shadow mode only: the same recorder and
        #: redaction as the stdio relay. Bodies are recorded as their JSON messages, one per
        #: line; an event stream as each event's message.
        self._recorder: Recorder | None = None
        if getattr(args, "record", None):
            self._recorder = Recorder(
                open(args.record, "w", encoding="utf-8"),  # noqa: SIM115 -- closed at shutdown
                provenance=Provenance(args.record_provenance),
                session=uuid.uuid4().hex,
                policy=RedactionPolicy(
                    mode=RecordRedaction(args.record_redaction),
                    mask_numbers=args.record_mask_numbers,
                ),
                deterministic=False,
                background=True,
                # The relay's settings only: never the upstream URL (it may carry a token).
                config={
                    "mode": "shadow",
                    "retry": args.retry,
                    "transport": "streamable_http",
                    "call_deadline": args.call_deadline,
                    "listing_refresh": not args.no_listing_refresh,
                },
            )
        self.client = httpx2.AsyncClient(
            timeout=httpx2.Timeout(args.upstream_timeout, connect=5.0),
            limits=httpx2.Limits(keepalive_expiry=args.pool_idle_timeout),
            follow_redirects=False,
        )

    # -- audit ---------------------------------------------------------------------------------

    def log(self, event: str, **fields: Any) -> None:
        recorder = self._recorder
        if recorder is not None and event not in (INVOCATION_EVENT, INVOCATION_OPEN_EVENT):
            # Mirrored into the recording (redacted there), except the timing-dependent
            # invocation records, which stay in the audit log, as on stdio.
            try:
                recorder.audit({"event": event, **fields})
            except Exception:  # noqa: BLE001 -- a recorder never breaks a call
                self._recorder = None
        if self._audit is None:
            return
        record = {"ts": datetime.now(UTC).isoformat(), "event": event, **fields}
        with self._audit_lock:
            self._audit.write(json.dumps(record, default=str) + "\n")
            self._audit.flush()

    # -- recording ---------------------------------------------------------------------------

    def _tap(self, direction: Direction, item: Any) -> None:
        """One message as it crossed (a dict or list, or raw bytes). Never raises."""
        recorder = self._recorder
        if recorder is None or item is None:
            return
        try:
            line = (
                item
                if isinstance(item, bytes)
                else json.dumps(item, separators=(",", ":")).encode("utf-8")
            )
            recorder.message(direction, line.replace(b"\n", b" "))
        except Exception:  # noqa: BLE001 -- a recorder never breaks a call
            self._recorder = None

    def _tap_body(self, direction: Direction, content: bytes, content_type: str) -> None:
        """A whole HTTP body: a JSON message, or an event stream's messages."""
        if self._recorder is None or not content:
            return
        if content_type.startswith("text/event-stream"):
            for data in _sse_data(content.decode("utf-8", errors="replace")):
                self._tap(direction, data.encode("utf-8"))
            return
        try:
            parsed = json.loads(content)
        except ValueError:
            parsed = None
        self._tap(direction, parsed if isinstance(parsed, dict | list) else content)

    def close_recording(self) -> None:
        recorder, self._recorder = self._recorder, None
        if recorder is not None:
            recorder.close()

    # -- forwarding ------------------------------------------------------------------------------

    def _new_state(self) -> dict[str, Any]:
        """
        One client request's attempt counters, its token among live requests, the faults it
        met (for its ``invocation`` record), when it started, and the answer it was sent.
        ``inv`` pairs its ``invocation_open`` line with that record. ``in_doubt``: an attempt
        ended with its outcome unknown (D15: a later attempt's error then settles nothing).
        """
        return {
            "attempts": 0,
            "in_doubt": False,
            "reopened": 0,
            "token": next(self._tokens),
            "inv": secrets.token_hex(8),
            "faults": [],
            "t0": time.monotonic(),
            "final": None,
        }

    def _open(
        self, session: Session | None, message: dict[str, Any], state: dict[str, Any]
    ) -> None:
        """
        An ``invocation_open`` line as a request arrives: no arguments. A request the relay
        never finishes (it is stopped or killed first) is still counted, as ``unfinished``.
        """
        params = message.get("params")
        tool = params.get("name") if isinstance(params, dict) else None
        self.log(
            INVOCATION_OPEN_EVENT,
            inv=state["inv"],
            id=message.get("id"),
            session=session.client_id if session is not None else None,
            method=message.get("method"),
            tool=tool if message.get("method") == "tools/call" else None,
        )

    def _record(
        self,
        session: Session | None,
        message: dict[str, Any],
        state: dict[str, Any],
        final: dict[str, Any] | Response | None,
        *,
        kind: str | None = None,
    ) -> None:
        """One ``invocation`` audit record per client request: no arguments, no results."""
        if state.get("recorded"):
            return
        state["recorded"] = True
        held_record = state.get("guarded")
        if isinstance(held_record, Invocation):
            guarded_key = state.get("guarded_key")
            if guarded_key is not None and self._guarded.get(guarded_key) is held_record:
                del self._guarded[guarded_key]
            held_record.asked = asks_client(final)
            held_record.doubtful = lost_reply(final)
            held_record.finished_at = time.monotonic()
            held_record.state = _guard_state(final, kind)  # last: other threads go by it
            held_record.notify_finished()
        if kind is None:
            if isinstance(final, Response):
                kind, outcome = resolution(None, status=final.status_code)
            else:
                kind, outcome = resolution(final)
            kind = with_faults(kind, state["faults"])
        else:
            outcome = None
        params = message.get("params")
        tool = params.get("name") if isinstance(params, dict) else None
        self.log(
            INVOCATION_EVENT,
            inv=state.get("inv"),
            id=message.get("id"),
            session=session.client_id if session is not None else None,
            method=message.get("method"),
            tool=tool if message.get("method") == "tools/call" else None,
            keyed=bool(
                isinstance(params, dict)
                and isinstance(params.get("_meta"), dict)
                and IDEMPOTENCY_KEY in params["_meta"]
            ),
            attempts=state["attempts"],
            faults=list(state["faults"]),
            deadline_resends=state.get("deadline_resends", 0),
            resolution=kind,
            server_outcome=outcome,
            ms=round((time.monotonic() - state["t0"]) * 1000),
        )

    def _release(self, session: Session | None, client_id: Any, state: dict[str, Any]) -> None:
        """The request has its final answer: a cancellation no longer goes to its attempts."""
        scope = (session.client_id if session is not None else None, _key(client_id))
        live = self._live.get(scope)
        if live is not None:
            live.pop(state["token"], None)
            if not live:
                del self._live[scope]

    def _headers(self, request: Request, session: Session | None) -> dict[str, str]:
        out = {k: v for k, v in request.headers.items() if k.lower() not in HOP}
        if session is not None and session.upstream_id is not None:
            out[SESSION_HEADER] = session.upstream_id
        return out

    def _session(self, request: Request) -> tuple[Session | None, Response | None]:
        client_session = request.headers.get(SESSION_HEADER)
        if client_session is None:
            return None, None
        session = self.sessions.get(client_session)
        if session is None:
            return None, Response(status_code=404)  # as a server would: start a new session
        return session, None

    async def handle(self, request: Request) -> Response:
        if request.method == "POST":
            return await self.post(request)
        if request.method == "GET":
            return await self.get(request)
        return await self.delete(request)

    async def post(self, request: Request) -> Response:
        if self._recorder is None:
            return await self._post(request)
        self._tap_body(
            Direction.CLIENT_TO_RELAY,
            await request.body(),
            request.headers.get("content-type", "application/json"),
        )
        response = await self._post(request)
        if isinstance(response, StreamingResponse):
            response.body_iterator = self._tapped(response.body_iterator)
        else:
            self._tap_body(
                Direction.RELAY_TO_CLIENT,
                bytes(response.body),
                response.headers.get("content-type", ""),
            )
        return response

    async def _tapped(self, chunks: Any) -> AsyncIterator[bytes]:
        async for chunk in chunks:
            raw = chunk if isinstance(chunk, bytes) else str(chunk).encode("utf-8")
            self._tap_body(Direction.RELAY_TO_CLIENT, raw, "text/event-stream")
            yield raw

    async def _post(self, request: Request) -> Response:
        body = await request.body()
        try:
            message = json.loads(body)
        except ValueError:
            message = None
        session, refused = self._session(request)
        if refused is not None:
            return refused
        is_request = isinstance(message, dict) and "method" in message and "id" in message
        if not is_request:
            return await self.forward_other(request, body, message, session)
        assert isinstance(message, dict)
        if message.get("method") == "initialize" and session is None:
            return await self.open_session(request, message)
        return await self.relay_request(request, message, session)

    async def forward_other(
        self, request: Request, body: bytes, message: Any, session: Session | None
    ) -> Response:
        """A notification, a client's answer to a server request, or a batch: forwarded."""
        bodies = [body]
        if (
            isinstance(message, dict)
            and message.get("method") == "notifications/cancelled"
            and isinstance(message.get("params"), dict)
        ):
            self._resend_cancelled(message["params"].get("requestId"), session)
            targets = self._cancel_targets(message["params"].get("requestId"), session)
            if targets is None:
                return Response(status_code=202)
            if targets:
                bodies = [
                    json.dumps(
                        {**message, "params": {**message["params"], "requestId": t}}
                    ).encode()
                    for t in targets
                ]
        answer: httpx2.Response | None = None
        for one in bodies:
            forwarded = await self._forward_one(request, one, session)
            if isinstance(forwarded, Response):
                return forwarded
            answer = forwarded
        assert answer is not None
        if (
            isinstance(message, dict)
            and message.get("method") == "notifications/initialized"
            and session is not None
        ):
            session.initialized = True
        return self._plain(answer, session)

    def _key_resend(
        self, message: dict[str, Any], session: Session | None, state: dict[str, Any]
    ) -> dict[str, Any]:
        """
        ``--hold-resends`` on a tool with a ``resend_key``: the call with the provider's key of
        the earlier identical call it repeats (any session), or a key of its own. Shadow mode
        only logs and sends the call as it came.
        """
        guard = self.resend_guard
        params = message.get("params")
        if guard is None or not isinstance(params, dict) or not guard.keyed(params.get("name")):
            return message
        client_id = message.get("id")
        tool = params["name"]
        record = Invocation(client_id, "tools/call", tool, state=ExecutionState.SENT)
        try:
            arguments, repeat = guard.claim_keyed(tool, params.get("arguments"), record)
        except Exception as exc:  # noqa: BLE001 -- fail open: the call goes on as without it
            self.log("internal_error", where="resend guard", error=repr(exc))
            return message
        session_id = session.client_id if session is not None else None
        state["guarded"] = record
        state["guarded_tool"] = None if self.shadow else tool
        state["guarded_key"] = (session_id, _key(client_id))
        self._guarded[state["guarded_key"]] = record
        if repeat is not None:
            event = "resend_would_key" if self.shadow else "resend_keyed"
            self.log(event, category="D", id=client_id, session=session_id, **repeat.to_dict())
            if repeat.replaced is not None and not self.shadow:
                state["rekeyed"] = repeat
        if self.shadow or arguments == params.get("arguments"):
            return message
        return {**message, "params": {**params, "arguments": arguments}}

    def _resend_cancelled(self, request_id: Any, session: Session | None) -> None:
        """
        ``--hold-resends``: the client cancelled a guarded call: it counts as ended now, outcome
        unknown, so the hold on identical calls lasts the window from here, not indefinitely.
        """
        if self.resend_guard is None or request_id is None:
            return
        key = (session.client_id if session is not None else None, _key(request_id))
        if self.resend_guard.client_cancelled(self._guarded.get(key)):
            self.log("resend_window_started", category="D", id=request_id, cause="cancelled")

    def _cancel_targets(self, request_id: Any, session: Session | None) -> list[str] | None:
        """
        The attempts a client's cancellation of *request_id* goes to: every attempt of that
        request (a raced request has two), and nothing of any other client's. ``[]``: no live
        request of this client has that id (forwarded as it is). ``None``: two live requests
        share it -- possible only without sessions, where two clients cannot be told apart --
        so cancelling either could stop the other client's call; the cancellation, advisory in
        MCP, is dropped instead.
        """
        live = self._live.get(
            (session.client_id if session is not None else None, _key(request_id))
        )
        if not live:
            return []
        if len(live) > 1:
            self.log("cancel_ambiguous", request=request_id)
            return None
        return list(next(iter(live.values())))

    async def _forward_one(
        self, request: Request, body: bytes, session: Session | None
    ) -> httpx2.Response | Response:
        """One notification (or another message that is not a request); a lost session reopened."""
        for _ in range(2):
            try:
                answer = await self.client.post(
                    self.upstream, content=body, headers=self._headers(request, session)
                )
            except httpx2.TransportError as exc:
                self.log("forward_failed", error=f"{type(exc).__name__}: {exc}")
                return Response(status_code=502)
            self._tap_body(Direction.RELAY_TO_SERVER, body, "application/json")
            self._tap_body(
                Direction.SERVER_TO_RELAY, answer.content, answer.headers.get("content-type", "")
            )
            lost = (
                session is not None
                and not self.passthrough
                and (
                    answer.status_code == 404
                    or (answer.status_code == 400 and says_session_unknown(answer.content))
                )
            )
            if not lost:
                break
            assert session is not None
            if not await self.reopen(session, request):
                break
        return answer

    def _plain(self, answer: httpx2.Response, session: Session | None) -> Response:
        headers = {
            k: v
            for k, v in answer.headers.items()
            if k.lower() not in HOP and k != "content-encoding"
        }
        if session is not None and SESSION_HEADER in answer.headers:
            headers[SESSION_HEADER] = session.client_id
        return Response(content=answer.content, status_code=answer.status_code, headers=headers)

    # -- sessions ----------------------------------------------------------------------------------

    async def open_session(self, request: Request, message: dict[str, Any]) -> Response:
        headers = self._headers(request, None)
        try:
            answer = await self.client.post(self.upstream, json=message, headers=headers)
        except httpx2.TransportError as exc:
            self.log("initialize_failed", error=f"{type(exc).__name__}: {exc}")
            return Response(status_code=502)
        self._tap(Direction.RELAY_TO_SERVER, message)
        self._tap_body(
            Direction.SERVER_TO_RELAY, answer.content, answer.headers.get("content-type", "")
        )
        upstream_id = answer.headers.get(SESSION_HEADER)
        if upstream_id is None:
            return self._plain(answer, None)  # a server without sessions: nothing to map
        client_id = secrets.token_hex(16)
        session = Session(client_id, upstream_id, message, headers)
        self.sessions[client_id] = session
        self.log("session_opened", session=client_id, upstream=upstream_id)
        return self._plain(answer, session)

    async def reopen(self, session: Session, request: Request) -> bool:
        """The server lost the session: open another with the client's handshake replayed."""
        stale = session.upstream_id
        async with session.lock:
            if session.upstream_id != stale:
                return True  # another request already reopened it
            headers = {**session.headers, **self._headers(request, None)}
            try:
                answer = await self.client.post(
                    self.upstream, json=session.initialize, headers=headers
                )
                upstream_id = answer.headers.get(SESSION_HEADER)
                if answer.status_code != 200 or upstream_id is None:
                    self.log(
                        "session_reopen_failed",
                        session=session.client_id,
                        status=answer.status_code,
                    )
                    return False
                headers[SESSION_HEADER] = upstream_id
                note = {"jsonrpc": "2.0", "method": "notifications/initialized"}
                await self.client.post(self.upstream, json=note, headers=headers)
            except httpx2.TransportError as exc:
                self.log(
                    "session_reopen_failed",
                    session=session.client_id,
                    error=f"{type(exc).__name__}: {exc}",
                )
                return False
            session.upstream_id = upstream_id
            self.log(
                "session_reopened", session=session.client_id, stale=stale, upstream=upstream_id
            )
            return True

    async def delete(self, request: Request) -> Response:
        session, refused = self._session(request)
        if refused is not None:
            return refused
        try:
            answer = await self.client.delete(
                self.upstream, headers=self._headers(request, session)
            )
        except httpx2.TransportError:
            return Response(status_code=502)
        if session is not None:
            self.sessions.pop(session.client_id, None)
        return self._plain(answer, session)

    async def get(self, request: Request) -> Response:
        """The server-to-client event stream: relayed as it is."""
        session, refused = self._session(request)
        if refused is not None:
            return refused
        headers = self._headers(request, session)
        if LAST_EVENT_ID in request.headers:
            headers[LAST_EVENT_ID] = request.headers[LAST_EVENT_ID]
        upstream = self.client.build_request("GET", self.upstream, headers=headers)
        try:
            answer = await self.client.send(upstream, stream=True)
        except httpx2.TransportError:
            return Response(status_code=502)
        if answer.status_code != 200:
            await answer.aread()
            await answer.aclose()
            return self._plain(answer, session)

        async def stream() -> AsyncIterator[bytes]:
            try:
                async for chunk in answer.aiter_raw():
                    yield chunk
            except httpx2.TransportError:
                return
            finally:
                await answer.aclose()

        out = {"content-type": answer.headers.get("content-type", "text/event-stream")}
        if session is not None:
            out[SESSION_HEADER] = session.client_id
        return StreamingResponse(stream(), status_code=200, headers=out)

    # -- requests --------------------------------------------------------------------------------

    def _keyed(self, message: dict[str, Any]) -> tuple[dict[str, Any], bool, str | None]:
        """The request as sent (a key added if its tool advertises keys), keyed?, tool name."""
        if message.get("method") != "tools/call":
            return message, False, None
        raw = message.get("params")
        params: dict[str, Any] = raw if isinstance(raw, dict) else {}
        name = params.get("name")
        tool = name if isinstance(name, str) else None
        definition = self.tools.get(tool) if tool else None
        if not self.keys or definition is None or not tool_supports_keys(definition):
            return message, False, tool
        return with_key(message, new_key()), True, tool

    def _declaration(self, tool: str | None) -> Any:
        definition = self.tools.get(tool or "")
        annotations = definition.get("annotations") if definition else None
        return self.effects.of(
            tool or "",
            annotations=annotations if isinstance(annotations, dict) else None,
            trust_read_only_hints=self.trust_read_only_hints,
        )

    def _decide(
        self,
        message: dict[str, Any],
        observed: Observed,
        attempts: int,
        keyed: bool,
        tool: str | None,
    ) -> tuple[bool, str]:
        method = str(message.get("method"))
        if self.retry != "auto":
            return False, "retry off"
        if method == "tools/call":
            verdict = decide_retry(
                observed,
                self._declaration(tool),
                attempts_made=attempts,
                reread_unknown=True,
                keyed=keyed,
            )
            return verdict.retry, verdict.reason
        if method in SAFE_METHODS and attempts < DEFAULT_MAX_ATTEMPTS:
            return True, f"{method} changes nothing on the server; requested again"
        return False, f"{method} is not known to be safe to send twice"

    def _may_have_effect(self, method: str, tool: str | None) -> bool:
        """A request an attempt can change something by: a tools/call not declared a read."""
        if method != "tools/call":
            return False
        declaration = self._declaration(tool)
        return not (declaration.declared and declaration.effect.value == "read_only")

    def _recoverable(self, method: str, tool: str | None, keyed: bool) -> bool:
        """A request the relay may send again after a deadline: it cannot run twice."""
        if method in SAFE_METHODS or keyed:
            return True
        if method != "tools/call":
            return False
        declaration = self._declaration(tool)
        return bool(declaration.declared and declaration.effect.value == "read_only")

    def _hold_resend(
        self, message: dict[str, Any], session: Session | None, state: dict[str, Any]
    ) -> Response | None:
        """
        ``--hold-resends``: the "not sent" answer for a call identical to a declared
        ``non_idempotent`` call that may already have run, or None to send it. Shadow mode
        only logs. A call let through is remembered (``state["guarded"]``) until it settles.
        """
        guard = self.resend_guard
        params = message.get("params")
        if guard is None or not isinstance(params, dict) or not guard.guards(params.get("name")):
            return None
        if guard.keyed(params.get("name")):
            return None  # keyed, never held (_key_resend)
        client_id = message.get("id")
        tool = params["name"]
        record = Invocation(client_id, "tools/call", tool, state=ExecutionState.SENT)
        try:
            held = guard.claim(tool, params.get("arguments"), record)
        except Exception as exc:  # noqa: BLE001 -- fail open: the call goes on as without it
            self.log("internal_error", where="resend guard", error=repr(exc))
            return None
        session_id = session.client_id if session is not None else None
        if held is None:
            state["guarded"] = record
            state["guarded_tool"] = None if self.shadow else tool
            state["guarded_key"] = (session_id, _key(client_id))
            self._guarded[state["guarded_key"]] = record
            return None
        if self.shadow:
            self.log("resend_would_hold", category="D", id=client_id, session=session_id,
                     **held.to_dict())  # fmt: skip
            return None
        self.log("resend_held", category="D", id=client_id, session=session_id, **held.to_dict())
        answer = held_response(
            message,
            held,
            code=UNKNOWN_OUTCOME_CODE,
            state_key=UNKNOWN_OUTCOME_KEY,
            held_as=self.held_as,
        )
        return self._json_answer("tools/call", answer, session)

    async def relay_request(
        self, request: Request, message: dict[str, Any], session: Session | None
    ) -> Response:
        method = str(message.get("method"))
        if method == "tools/list":
            self._lists.observe_request(message)
        state = self._new_state()
        self._open(session, message, state)
        original: dict[str, Any] | None = None
        if method == "tools/call" and not self.passthrough:
            message = self._key_resend(message, session, state)
            held = self._hold_resend(message, session, state)
            if held is not None:
                self._record(session, message, state, None, kind="refused")
                return held
            checked = await self._check_call(request, message, session)
            if isinstance(checked, Response):
                self._record(session, message, state, None, kind="refused")
                return checked
            if checked != message:
                original = message  # S4.1: forwarded changed; the client's own is the fallback
            message = checked
        return await self._send_call(request, message, session, state, method, original)

    async def _send_call(
        self,
        request: Request,
        message: dict[str, Any],
        session: Session | None,
        state: dict[str, Any],
        method: str,
        original: dict[str, Any] | None = None,
    ) -> Response:
        """Send *message* and answer the client; *original*: the client's own call, if repaired."""
        sent, keyed, tool = self._keyed(message)
        if (
            self.deadline is not None
            and self.retry == "auto"
            and self._recoverable(method, tool, keyed)
        ):
            raced = await self._race(request, message, sent, session, keyed, tool, state)
            if original is not None and self._falls_back(raced, message.get("id"), tool):
                return await self._send_call(request, original, session, state, method)
            self._record(session, sent, state, raced)
            return self._json_answer(method, _noted(raced, state), session)
        first = await self._attempt(request, sent, session, state)
        # The response form follows the first answer: an event stream is relayed as one.
        if (
            first.kind == "answer"
            and first.response is not None
            and first.message is None
            and first.response.headers.get("content-type", "").startswith("text/event-stream")
        ):
            out = {"content-type": "text/event-stream", "cache-control": "no-cache"}
            if session is not None:
                out[SESSION_HEADER] = session.client_id
            events = self._stream(request, message, sent, session, state, first, keyed, tool)
            return StreamingResponse(_released(events, self, session, sent, state), headers=out)
        final = await self._settle(request, message, sent, session, state, first, keyed, tool)
        if original is not None and self._falls_back(final, message.get("id"), tool):
            return await self._send_call(request, original, session, state, method)
        self._record(session, sent, state, final)
        return self._json_answer(method, _noted(final, state), session)

    def _falls_back(
        self, final: dict[str, Any] | Response, client_id: Any, tool: str | None
    ) -> bool:
        """
        S4.1: the server rejected a call StateGuard repaired (a JSON answer). Send the client's
        own call instead, once, only where that cannot run anything twice: the server refused
        the arguments themselves (JSON-RPC -32602, saying nothing ran), or the operator
        declared the tool safe to repeat. An event-stream answer is delivered as sent.
        """
        if self.shadow or not isinstance(final, dict):
            return False
        error, result = final.get("error"), final.get("result")
        if not (isinstance(error, dict) or (isinstance(result, dict) and result.get("isError"))):
            return False
        data = error.get("data") if isinstance(error, dict) else None
        says_what_ran = isinstance(data, dict) and (
            IDEMPOTENCY_OUTCOME in data or EXECUTION_STATE in data
        )
        rejected = (
            isinstance(error, dict) and error.get("code") == INVALID_PARAMS and not says_what_ran
        )
        declaration = self._declaration(tool)
        repeatable = bool(declaration.declared and declaration.effect.repeatable)
        acted = rejected or repeatable
        self.log(
            "repair_fallback",
            category="A",
            id=client_id,
            tool=tool,
            acted=acted,
            reason=(
                "invalid params: the server ran nothing; the client's own call is sent"
                if rejected
                else f"declared {declaration.effect.value}: the client's own call is sent"
                if repeatable
                else "the server rejected the repaired call and it may have run (not -32602, "
                "not declared safe to repeat): its answer is delivered as sent"
            ),
        )
        return acted

    def _json_answer(
        self, method: str, final: dict[str, Any] | Response, session: Session | None
    ) -> Response:
        if isinstance(final, Response):
            return final
        self._learn(method, final)
        out = {"content-type": "application/json"}
        if session is not None:
            out[SESSION_HEADER] = session.client_id
        return Response(content=json.dumps(final), status_code=200, headers=out)

    def _definitive(self, final: dict[str, Any] | Response, keyed: bool) -> bool:
        """An answer that settles it: not the relay's own "unknown", nor "still running"."""
        if isinstance(final, Response) or "result" in final:
            return True
        error = final.get("error")
        if not isinstance(error, dict):
            return True
        data = error.get("data")
        if isinstance(data, dict) and data.get(UNKNOWN_OUTCOME_KEY) == "unknown":
            return False
        return not (keyed and error.get("code") in (IN_DOUBT_CODE, IN_PROGRESS_CODE))

    async def _race(
        self,
        request: Request,
        message: dict[str, Any],
        sent: dict[str, Any],
        session: Session | None,
        keyed: bool,
        tool: str | None,
        state: dict[str, Any],
    ) -> dict[str, Any] | Response:
        """
        A recoverable request under ``--call-deadline``. If it has no answer in
        time, it is sent once more -- the first attempt stays open -- and the
        first answer that settles it wins; the other is abandoned. A keyed
        resend answered "in doubt" waits one more deadline for the original's
        late answer before that answer is delivered. One answered "still
        running" (-32011) waits for the original however long it takes (each
        attempt is bounded by ``--upstream-timeout``): the server says the call
        is executing, so its answer is coming, and delivering "still running"
        would turn a slow success into an unresolved call.
        """
        assert self.deadline is not None
        client_id = message.get("id")
        # Each answer is tagged with its attempt: 0 the original, 1 the resend.
        send, receive = anyio.create_memory_object_stream[tuple[int, dict[str, Any] | Response]](2)

        async def racer(attempt_index: int) -> None:
            first = await self._attempt(request, sent, session, state)
            answer = await self._settle(request, message, sent, session, state, first, keyed, tool)
            await send.send((attempt_index, answer))

        winner: dict[str, Any] | Response | None = None
        fallback: dict[str, Any] | Response | None = None
        try:
            async with anyio.create_task_group() as tg:
                tg.start_soon(racer, 0)
                got: tuple[int, dict[str, Any] | Response] | None = None
                with anyio.move_on_after(self.deadline):
                    got = await receive.receive()
                if got is not None:
                    winner = got[1]
                else:
                    state["faults"].append("deadline")
                    state["in_doubt"] = True
                    retry, why = self._decide(
                        message, Observed.UNKNOWN_DEADLINE, state["attempts"], keyed, tool
                    )
                    self.log(
                        "retry_decision",
                        id=client_id,
                        method=message.get("method"),
                        tool=tool,
                        keyed=keyed,
                        observed=Observed.UNKNOWN_DEADLINE.value,
                        attempts=state["attempts"],
                        retry=retry,
                        reason=why,
                    )
                    pending = 1
                    if retry:
                        tg.start_soon(racer, 1)
                        state["deadline_resends"] = 1
                        pending = 2
                    while pending:
                        # Unbounded while both run, and while the server says the call is
                        # still running; otherwise one more deadline once one has answered.
                        settling = fallback is not None and not _still_running(fallback)
                        wait = self.deadline if settling else math.inf
                        got = None
                        with anyio.move_on_after(wait):
                            got = await receive.receive()
                        if got is None:
                            break
                        attempt_index, answer = got
                        pending -= 1
                        if self._definitive(answer, keyed):
                            winner = answer
                            if attempt_index == 0 and "deadline" in state["faults"]:
                                # The original answered: the call was slow, not faulted.
                                state["faults"].remove("deadline")
                            break
                        fallback = answer
                        self.log("raced_answer_not_definitive", id=client_id)
                tg.cancel_scope.cancel()
        finally:
            self._release(session, client_id, state)
        if winner is not None:
            return winner
        return fallback if fallback is not None else unknown_outcome_response(client_id, "deadline")

    async def _attempt(
        self,
        request: Request,
        sent: dict[str, Any],
        session: Session | None,
        state: dict[str, Any],
    ) -> Attempt:
        """One attempt, until its headers (and, for JSON, its body)."""
        state["attempts"] += 1
        upstream_id = f"sg-{next(self._ids)}"
        scope = (session.client_id if session is not None else None, _key(sent.get("id")))
        self._live.setdefault(scope, {}).setdefault(state["token"], []).append(upstream_id)
        payload = {**sent, "id": upstream_id}
        deadline_at = time.monotonic() + self.connect_retry
        refused = False
        while True:
            try:
                upstream = self.client.build_request(
                    "POST", self.upstream, json=payload, headers=self._headers(request, session)
                )
                answer = await self.client.send(upstream, stream=True)
            except (httpx2.ConnectError, httpx2.ConnectTimeout, httpx2.PoolTimeout) as exc:
                # The connection was never opened: the request did not reach the server.
                if self.passthrough or time.monotonic() >= deadline_at:
                    self.log("not_sent", id=sent.get("id"), error=f"{type(exc).__name__}: {exc}")
                    state["faults"].append("not_sent")
                    return Attempt("not_sent", reason=str(exc))
                if not refused:
                    refused = True
                    state["faults"].append("connect_retry")
                await anyio.sleep(0.2)
                continue
            except httpx2.TransportError as exc:
                self.log("transport_lost", id=sent.get("id"), error=f"{type(exc).__name__}: {exc}")
                state["faults"].append("transport_lost")
                state["in_doubt"] = True
                return Attempt("unknown", reason="transport_closed")
            break
        self._tap(Direction.RELAY_TO_SERVER, payload)
        status = answer.status_code
        if status == 404 and session is not None and not self.passthrough:
            await answer.aread()
            await answer.aclose()
            state["faults"].append("session_lost")
            return Attempt("session_lost", response=answer)
        if status == 400 and session is not None and not self.passthrough:
            body = await answer.aread()
            await answer.aclose()
            if says_session_unknown(body):
                self.log("session_lost_400", id=sent.get("id"))
                state["faults"].append("session_lost")
                return Attempt("session_lost", response=answer)
            return Attempt("passthrough", response=answer, body=body)
        if status >= 500 and not self.passthrough:
            await answer.aread()
            await answer.aclose()
            self.log("server_error", id=sent.get("id"), status=status)
            state["faults"].append("server_error")
            state["in_doubt"] = True
            return Attempt("unknown", reason="server_error", response=answer)
        if status != 200:
            body = await answer.aread()
            await answer.aclose()
            return Attempt("passthrough", response=answer, body=body)
        attempt = Attempt("answer", response=answer, upstream_id=upstream_id)
        if answer.headers.get("content-type", "").startswith("text/event-stream"):
            return attempt
        try:
            body = await answer.aread()
        except httpx2.TransportError:
            self.log("transport_lost", id=sent.get("id"), phase="body")
            state["in_doubt"] = True
            return Attempt("unknown", reason="transport_closed")
        finally:
            await answer.aclose()
        try:
            parsed = json.loads(body)
        except ValueError:
            parsed = None
        if not isinstance(parsed, dict):
            return Attempt("passthrough", response=answer, body=body)
        self._tap(Direction.SERVER_TO_RELAY, parsed)
        attempt.message = parsed
        return attempt

    async def _events(
        self,
        request: Request,
        attempt: Attempt,
        session: Session | None,
        state: dict[str, Any] | None = None,
    ) -> AsyncIterator[tuple[str, dict[str, Any] | None]]:
        """
        The messages of an attempt's event stream: ``("event", message)`` for
        each one, then ``("end", answer)`` -- the answer, or None if the stream
        ended without it and could not be resumed.
        """
        assert attempt.response is not None
        upstream_id = attempt.upstream_id
        last_id: str | None = None
        response = attempt.response
        resumed = 0
        while True:
            lines = response.aiter_lines()
            answered = False
            try:
                async for event_id, data in sse_events(lines):
                    last_id = event_id or last_id
                    try:
                        message = json.loads(data)
                    except ValueError:
                        continue
                    self._tap(Direction.SERVER_TO_RELAY, message)
                    if (
                        isinstance(message, dict)
                        and message.get("id") == upstream_id
                        and "method" not in message
                    ):
                        answered = True
                        yield "end", message
                        return
                    yield "event", message
            except httpx2.TransportError as exc:
                self.log("stream_cut", id=upstream_id, error=f"{type(exc).__name__}: {exc}")
            finally:
                if answered:
                    # The server ends the stream after the answer: read to that end, off the
                    # client's path, so the connection goes back to the pool (S4.4).
                    self._drain_later(response, lines, upstream_id)
                else:
                    await response.aclose()
            if state is not None:
                state["faults"].append("stream_cut")
                state["in_doubt"] = True
            # Ended without the answer: resume it if the server numbered its events.
            if self.passthrough or last_id is None or session is None or resumed >= 3:
                yield "end", None
                return
            resumed += 1
            headers = {**self._headers(request, session), LAST_EVENT_ID: last_id}
            try:
                upstream = self.client.build_request("GET", self.upstream, headers=headers)
                response = await self.client.send(upstream, stream=True)
            except httpx2.TransportError:
                yield "end", None
                return
            if response.status_code != 200:
                await response.aclose()
                self.log("resume_refused", id=upstream_id, status=response.status_code)
                yield "end", None
                return
            self.log("stream_resumed", id=upstream_id, last_event_id=last_id)

    def _drain_later(
        self, response: httpx2.Response, lines: AsyncIterator[str], upstream_id: Any
    ) -> None:
        """
        Read what is left of an answered event stream, then close it, in the background.

        httpx reuses a connection only once its response was read to the end; closing a
        stream at the answer event (before the server's end of stream) drops the connection,
        so every call over an event stream paid a new TCP connection. Bounded: a server that
        keeps the stream open after the answer, or sends more than ``DRAIN_BYTES``, is closed
        after ``DRAIN_SECONDS`` as before. Anything read here is dropped, as it was.
        """

        async def drain() -> None:
            read, complete = 0, False
            try:
                async with asyncio.timeout(DRAIN_SECONDS):
                    async for line in lines:
                        read += len(line) + 1
                        if read > DRAIN_BYTES:
                            break
                    else:
                        complete = True
            except (TimeoutError, httpx2.HTTPError):
                pass
            finally:
                with contextlib.suppress(httpx2.HTTPError):
                    await response.aclose()
            if not complete:
                self.log("stream_not_drained", id=upstream_id, bytes=read)

        task = asyncio.get_running_loop().create_task(drain())
        self._drains.add(task)
        task.add_done_callback(self._drains.discard)

    async def _stream(
        self,
        request: Request,
        message: dict[str, Any],
        sent: dict[str, Any],
        session: Session | None,
        state: dict[str, Any],
        first: Attempt,
        keyed: bool,
        tool: str | None,
    ) -> AsyncIterator[bytes]:
        client_id = message.get("id")
        attempt = first
        while True:
            answer: dict[str, Any] | None = None
            async for kind, item in self._events(request, attempt, session, state):
                if kind == "event" and item is not None:
                    yield sse(item)
                elif kind == "end":
                    answer = item
            if answer is not None:
                again = await self._again_after_internal_error(
                    request, message, sent, session, state, answer, keyed, tool
                )
                if again is not None:
                    settled = await self._settle(
                        request, message, sent, session, state, again, keyed, tool
                    )
                    final = _as_message(client_id, settled)
                else:
                    final = {**answer, "id": client_id}
                self._learn(str(message.get("method")), final)
                self._release(session, client_id, state)
                state["final"] = final
                yield sse(_noted(final, state))
                return
            # The stream ended without the answer, and could not be resumed.
            if self.passthrough:
                self._release(session, client_id, state)
                return  # forward only: the client sees the stream end, as without the relay
            attempt = await self._recover(
                request,
                message,
                sent,
                session,
                state,
                Attempt("unknown", reason="stream_cut"),
                keyed,
                tool,
            )
            if attempt.kind == "passthrough":
                # The server answered a resend with an error status: its answer, if it is one.
                self._release(session, client_id, state)
                parsed = _json_object(attempt.body)
                state["final"] = (
                    {**parsed, "id": client_id}
                    if parsed is not None
                    else unknown_outcome_response(client_id, "server_error")
                )
                yield sse(state["final"])
                return
            if attempt.kind != "answer" or attempt.response is None:
                final_message = self._final(client_id, attempt, state)
                self._release(session, client_id, state)
                state["final"] = final_message
                yield sse(final_message)
                return
            if attempt.message is not None:
                again = await self._again_after_internal_error(
                    request, message, sent, session, state, attempt.message, keyed, tool
                )
                if again is not None:
                    settled = await self._settle(
                        request, message, sent, session, state, again, keyed, tool
                    )
                    final = _as_message(client_id, settled)
                else:
                    final = {**attempt.message, "id": client_id}
                self._release(session, client_id, state)
                self._learn(str(message.get("method")), final)
                state["final"] = final
                yield sse(_noted(final, state))
                return

    async def _settle(
        self,
        request: Request,
        message: dict[str, Any],
        sent: dict[str, Any],
        session: Session | None,
        state: dict[str, Any],
        attempt: Attempt,
        keyed: bool,
        tool: str | None,
    ) -> dict[str, Any] | Response:
        """Drive a request to its final answer, buffered (a JSON response)."""
        client_id = message.get("id")
        while True:
            if attempt.kind == "answer":
                answer: dict[str, Any] | None = attempt.message
                if answer is None:
                    async for kind, item in self._events(request, attempt, session, state):
                        if kind == "end":
                            answer = item
                if answer is not None:
                    again = await self._again_after_internal_error(
                        request, message, sent, session, state, answer, keyed, tool
                    )
                    if again is not None:
                        attempt = again
                        continue
                    self._release(session, client_id, state)
                    return {**answer, "id": client_id}
                attempt = Attempt("unknown", reason="stream_cut")
            if self.passthrough and attempt.kind in ("unknown", "not_sent"):
                self._release(session, client_id, state)
                return Response(status_code=502)  # forward only: a broken exchange, as without it
            if attempt.kind == "passthrough":
                self._release(session, client_id, state)
                assert attempt.response is not None
                return Response(
                    content=attempt.body,
                    status_code=attempt.response.status_code,
                    headers={
                        "content-type": attempt.response.headers.get(
                            "content-type", "application/json"
                        )
                    },
                )
            attempt = await self._recover(
                request, message, sent, session, state, attempt, keyed, tool
            )
            if attempt.kind in ("not_sent", "unknown", "session_lost", "final"):
                self._release(session, client_id, state)
                return self._final(client_id, attempt, state)

    async def _again_after_internal_error(
        self,
        request: Request,
        message: dict[str, Any],
        sent: dict[str, Any],
        session: Session | None,
        state: dict[str, Any],
        answer: dict[str, Any],
        keyed: bool,
        tool: str | None,
    ) -> Attempt | None:
        """
        An answer the client cannot use as it stands: a JSON-RPC internal error (-32603), or a
        response that is not conformant JSON-RPC 2.0 (category C; nothing in it says what
        happened, so the outcome is unknown). One more attempt if the request is safe to repeat
        (a keyed call, a declared read or idempotent tool, a request that changes nothing), as
        the stdio relay decides it. Otherwise: an internal error stands (``None``); a
        non-conformant answer is replaced by "outcome unknown" -- passed through, a client's
        SDK turns it into a parse error, a false failure when the call ran (A2). Shadow mode
        passes it through as it came.
        """
        if self.passthrough or self.retry != "auto":
            return None
        error = answer.get("error")
        if not is_conformant_response(answer):
            observed, fault = Observed.UNKNOWN_TRANSPORT, "nonconformant"
            state["in_doubt"] = True
        elif (
            isinstance(error, dict)
            and error.get("code") == INTERNAL_ERROR_CODE
            and classify_response(answer).observed is Observed.SERVER_ERROR
        ):
            observed, fault = Observed.SERVER_ERROR, "internal_error"
        else:
            return None
        retry, why = self._decide(message, observed, state["attempts"], keyed, tool)
        self.log(
            "retry_decision",
            id=message.get("id"),
            method=message.get("method"),
            tool=tool,
            keyed=keyed,
            observed=observed.value,
            attempts=state["attempts"],
            retry=retry,
            reason=why,
        )
        if fault == "nonconformant":
            action = "resent" if retry else ("passed_through" if self.shadow else "unknown")
            self.log("nonconformant_answer", category="C", id=message.get("id"), action=action)
            if self.shadow:
                return None
            if not retry:
                state["faults"].append(fault)
                return Attempt("final", reason="nonconformant")
        if not retry:
            method = str(message.get("method"))
            if state["in_doubt"] and not self.shadow and self._may_have_effect(method, tool):
                # D15 (R1): an earlier attempt's outcome is unknown -- it may have run -- and
                # this internal error answers only the last attempt. Passed on, it would tell
                # the client the call failed: a false failure when the earlier one ran.
                self.log("internal_error_after_unknown", id=message.get("id"), action="unknown")
                state["faults"].append(fault)
                return Attempt("final", reason="in_doubt")
            return None
        state["faults"].append(fault)
        return await self._attempt(request, sent, session, state)

    async def _recover(
        self,
        request: Request,
        message: dict[str, Any],
        sent: dict[str, Any],
        session: Session | None,
        state: dict[str, Any],
        attempt: Attempt,
        keyed: bool,
        tool: str | None,
    ) -> Attempt:
        """After a failed attempt: the next attempt, or a final ``Attempt`` to answer from."""
        client_id = message.get("id")
        while True:
            if attempt.kind == "unknown":
                # It may have run (S6, q 20%): a later "not sent" settles nothing.
                state["in_doubt"] = True
            if attempt.kind == "session_lost":
                if session is None or state["reopened"] >= 2:
                    return Attempt("final", message=None, reason="session_lost")
                state["reopened"] += 1
                if not await self.reopen(session, request):
                    return Attempt("final", reason="session_lost")
                # A 404 for a lost session: the request was not processed. Sent again as it was.
                self.log("resent", id=client_id, why="session lost; the request was not processed")
                attempt = await self._attempt(request, sent, session, state)
                if attempt.kind in ("answer", "passthrough"):
                    return attempt
                continue
            if attempt.kind == "not_sent":
                return Attempt("not_sent")
            if attempt.kind == "unknown":
                observed = (
                    Observed.UNKNOWN_DEADLINE
                    if attempt.reason == "deadline"
                    else Observed.UNKNOWN_TRANSPORT
                )
                retry, why = self._decide(message, observed, state["attempts"], keyed, tool)
                self.log(
                    "retry_decision",
                    id=client_id,
                    method=message.get("method"),
                    tool=tool,
                    keyed=keyed,
                    observed=observed.value,
                    attempts=state["attempts"],
                    retry=retry,
                    reason=why,
                )
                if not retry:
                    return Attempt("final", reason=attempt.reason or "transport_closed")
                if observed is Observed.UNKNOWN_TRANSPORT and self.resend_backoff > 0:
                    # Not at once into a server that may be going down (C1): a connection to a
                    # dying process can be accepted and reset, and that would spend the attempt.
                    await anyio.sleep(self.resend_backoff)
                attempt = await self._attempt(request, sent, session, state)
                if attempt.kind in ("answer", "passthrough"):
                    return attempt
                continue
            return attempt

    def _final(
        self, client_id: Any, attempt: Attempt, state: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        not_sent = attempt.kind == "not_sent" or (
            attempt.kind == "final" and attempt.reason == "session_lost"
        )
        if not_sent and state is not None and state.get("in_doubt"):
            # The last attempt did not reach the server, but an earlier one may have run (a
            # crash after its record, then a lost session): never "not sent" (S6 run 25).
            return unknown_outcome_response(client_id, "in_doubt_not_sent")
        if attempt.kind == "not_sent":
            return not_sent_response(client_id)
        if attempt.kind == "final" and attempt.reason == "session_lost":
            return {
                "jsonrpc": "2.0",
                "id": client_id,
                "error": {
                    "code": UNKNOWN_OUTCOME_CODE,
                    "message": "MCP server lost the session and a new one could not be opened; "
                    "the request was not processed.",
                    "data": {UNKNOWN_OUTCOME_KEY: "not_sent"},
                },
            }
        return unknown_outcome_response(client_id, attempt.reason or "transport_closed")

    def _learn(self, method: str, answer: dict[str, Any]) -> None:
        """Keep the tool definitions a ``tools/list`` answer carries."""
        if method != "tools/list":
            return
        result = answer.get("result")
        tools = result.get("tools") if isinstance(result, dict) else None
        if not isinstance(tools, list):
            return
        for tool in tools:
            if isinstance(tool, dict) and isinstance(tool.get("name"), str):
                self.tools[tool["name"]] = tool
        complete = self._lists.observe_response(answer)
        if complete is not None:
            self._sync(complete, "client")

    def _sync(self, tools: list[Any], source: str) -> None:
        report = self.registry.sync(tools)
        self.log("tools_synced", source=source, summary=report.to_dict()["summary"])

    # -- checking calls against the server's schemas -----------------------------------------

    async def _check_call(
        self, request: Request, message: dict[str, Any], session: Session | None
    ) -> dict[str, Any] | Response:
        """
        The call to send (repaired, in auto mode, where that is safe), or the
        relay's own answer refusing it. A call is changed or refused only on a
        listing requested after it arrived (as the stdio relay does): a tool's
        schema may have changed since the last listing the relay saw.
        """
        try:
            call = ToolCallRequest.parse(message)
        except MalformedMessageError:
            return message  # the server's to reject
        outcome = self._evaluate(call)
        if outcome is None:
            return message
        listing = "current"
        if self.refresh and intervenes(call, outcome):
            if not await self._refresh_listing(request, session):
                self.log(
                    "call",
                    id=call.id,
                    tool=call.name,
                    action="unvalidated",
                    reason="could not confirm the tool listing is current; forwarded "
                    "unchanged rather than act on a possibly stale schema",
                )
                return message
            outcome = self._evaluate(call)
            if outcome is None:
                return message
            listing = "confirmed"
        elif not self.shadow and intervenes(call, outcome):
            # S4.1: refresh is off, so nothing confirms this listing is the server's current
            # one; a repair or refusal from a stale listing turns a correct call into a wrong
            # one. Withheld: the call goes as the client sent it, and the proposal is logged.
            self.log(
                "call",
                id=call.id,
                tool=call.name,
                action="unvalidated",
                auto_action=(outcome.auto_action or outcome.action).value,
                reason="refresh is off: the listing cannot be confirmed current, so StateGuard "
                "neither repairs nor refuses on it; forwarded unchanged",
                listing="unconfirmed",
                would_modify=False,
                proposal="withheld",
                withheld=proposal(call, outcome),
            )
            return message
        self.log(
            "call",
            id=call.id,
            tool=call.name,
            action=outcome.action.value,
            auto_action=(outcome.auto_action or outcome.action).value,
            proposal=proposal(call, outcome),
            reason=outcome.reason,
            listing=listing,
            would_modify=intervenes(call, outcome),
        )
        forwarded = forward_message(call, outcome)
        if forwarded is None:
            refused = refusal_response(call, outcome)
            out = {"content-type": "application/json"}
            if session is not None:
                out[SESSION_HEADER] = session.client_id
            return Response(content=json.dumps(refused), status_code=200, headers=out)
        return forwarded

    def _evaluate(self, call: ToolCallRequest) -> Any:
        try:
            return self.registry.process_call(call.name, call.arguments)
        except ToolNotFoundError:
            self.log(
                "call",
                id=call.id,
                tool=call.name,
                action="unvalidated",
                reason="no definition for this tool; forwarded for the server to answer",
            )
        except ToolSchemaUnusableError as exc:
            self.log(
                "call",
                id=call.id,
                tool=call.name,
                action="unvalidated",
                reason=f"schema unreadable; forwarded: {exc.cause}",
            )
        return None

    async def _refresh_listing(self, request: Request, session: Session | None) -> bool:
        """List the server's tools now, on the call's own session; True once synced."""
        tools: list[Any] = []
        cursor: str | None = None
        for page in itertools.count():
            params: dict[str, Any] = {"cursor": cursor} if cursor is not None else {}
            listing = {
                "jsonrpc": "2.0",
                "id": f"sg-list-{next(self._ids)}",
                "method": "tools/list",
                "params": params,
            }
            state = self._new_state()
            first = await self._attempt(request, listing, session, state)
            answer = await self._settle(
                request, listing, listing, session, state, first, False, None
            )
            result = answer.get("result") if isinstance(answer, dict) else None
            if not isinstance(result, dict) or not isinstance(result.get("tools"), list):
                self.log("tools_list_failed", page=page)
                return False
            tools.extend(result["tools"])
            for tool in result["tools"]:
                if isinstance(tool, dict) and isinstance(tool.get("name"), str):
                    self.tools[tool["name"]] = tool
            following = result.get("nextCursor")
            if not isinstance(following, str) or page >= 50:
                break
            cursor = following
        self._sync(tools, "relay")
        return True


async def _released(
    events: AsyncIterator[bytes],
    relay: Relay,
    session: Session | None,
    message: dict[str, Any],
    state: dict[str, Any],
) -> AsyncIterator[bytes]:
    """
    *events*, then the request released and recorded however the stream ends (its client gone,
    too: then it was sent no answer).
    """
    try:
        async for chunk in events:
            yield chunk
    finally:
        relay._release(session, message.get("id"), state)
        relay._record(session, message, state, state.get("final"))


_Answer = TypeVar("_Answer", dict[str, Any], dict[str, Any] | Response)


def _noted(final: _Answer, state: dict[str, Any]) -> _Answer:
    """*final*, saying so if the call went out with another key than the client gave, or if the
    answer leaves open whether it ran."""
    if not isinstance(final, dict):
        return final
    repeat, tool = state.get("rekeyed"), state.get("guarded_tool")
    if repeat is not None:
        final = with_note(final, repeat)
    return with_doubt(final, tool) if tool is not None and lost_reply(final) else final


def _as_message(client_id: Any, settled: dict[str, Any] | Response) -> dict[str, Any]:
    """A settled answer for an event stream: the server's error status becomes its body."""
    if isinstance(settled, dict):
        return settled
    parsed = _json_object(bytes(settled.body))
    if parsed is not None:
        return {**parsed, "id": client_id}
    return unknown_outcome_response(client_id, "server_error")


def _key(identifier: Any) -> str:
    return json.dumps(identifier)


def _json_object(body: bytes) -> dict[str, Any] | None:
    try:
        parsed = json.loads(body)
    except ValueError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _guard_state(final: dict[str, Any] | Response | None, kind: str | None) -> ExecutionState:
    """How a guarded call ended, for ``--hold-resends``: only "never ran" frees the hold."""
    if kind == "refused":
        return ExecutionState.ANSWERED_LOCALLY
    if isinstance(final, dict):
        error = final.get("error")
        data = error.get("data") if isinstance(error, dict) else None
        if isinstance(data, dict) and data.get(UNKNOWN_OUTCOME_KEY) == "not_sent":
            return ExecutionState.ANSWERED_LOCALLY
        if isinstance(data, dict) and data.get(UNKNOWN_OUTCOME_KEY) == "unknown":
            return ExecutionState.UNKNOWN
        return ExecutionState.COMPLETED
    if isinstance(final, Response) and final.status_code < 500:
        return ExecutionState.COMPLETED
    return ExecutionState.UNKNOWN  # no answer (the stream ended early, the client left) or 5xx


def _still_running(answer: dict[str, Any] | Response) -> bool:
    """A keyed server's "still running" (-32011): the call is executing, its answer is coming."""
    if isinstance(answer, Response):
        return False
    error = answer.get("error")
    return isinstance(error, dict) and error.get("code") == IN_PROGRESS_CODE


def build_app(relay: Relay, path: str) -> Starlette:
    async def endpoint(request: Request) -> Response:
        return await relay.handle(request)

    @contextlib.asynccontextmanager
    async def lifespan(_: Starlette) -> AsyncIterator[None]:
        try:
            yield
        finally:
            await relay.client.aclose()
            relay.close_recording()

    return Starlette(
        routes=[Route(path, endpoint, methods=["GET", "POST", "DELETE"])], lifespan=lifespan
    )


def build_parser(prog: str | None = None) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=prog, description="StateGuard relay for MCP over Streamable HTTP."
    )
    parser.add_argument("--listen", default="127.0.0.1:8800", help="host:port to serve on")
    parser.add_argument("--path", default="/mcp", help="the MCP endpoint path to serve")
    parser.add_argument("--passthrough", action="store_true", help="forward only (a baseline)")
    parser.add_argument(
        "--shadow", action="store_true", help="check calls and log; never change or refuse one"
    )
    parser.add_argument(
        "--no-listing-refresh",
        action="store_true",
        help="act on the last listing seen, without listing again first. Risky: on a stale "
        "listing a correct call can be 'repaired' into a wrong one (stdio relay docs, A1)",
    )
    parser.add_argument("--retry", choices=["off", "auto"], default="off")
    parser.add_argument("--no-idempotency-keys", action="store_true")
    parser.add_argument("--effects", help="operator effect declarations (JSON), as the stdio relay")
    parser.add_argument(
        "--hold-resends",
        type=float,
        metavar="SECONDS",
        help="As the stdio relay: hold a client's identical re-send of a tool declared "
        "non_idempotent in --effects while the earlier call is running or ended less than "
        "SECONDS ago (any session): it is answered 'not sent'. Default: off.",
    )
    parser.add_argument(
        "--held-as",
        choices=HELD_AS,
        default=HELD_AS[0],
        help="as the stdio relay: how a held call is answered, a JSON-RPC error (default) or a "
        "tool result with isError true",
    )
    parser.add_argument(
        "--hold-record",
        metavar="FILE",
        help="as the stdio relay: with --hold-resends, also keep the guarded calls in FILE, so "
        "they count after the relay restarts. One file per MCP server. 'shared' is the record that "
        "computers share ('stateguard memory --help'). Not used with --shadow",
    )
    parser.add_argument("--trust-read-only-hints", action="store_true")
    parser.add_argument(
        "--connect-retry",
        type=float,
        default=10.0,
        help="seconds to keep re-sending a request that could not be sent",
    )
    parser.add_argument(
        "--resend-backoff",
        type=float,
        default=0.2,
        help="seconds to wait before resending a request whose connection broke (the resend "
        "itself is decided as before: only what is safe to send twice)",
    )
    parser.add_argument(
        "--call-deadline",
        type=float,
        default=30.0,
        help="seconds before a recoverable request (a declared read, a request that changes "
        "nothing, a keyed call) is sent once more; the first answer wins, and a call still "
        "running is never answered as failed (needs --retry auto; default 30; 0 turns it off)",
    )
    parser.add_argument(
        "--upstream-timeout",
        type=float,
        default=300.0,
        help="seconds to wait for the server's answer",
    )
    parser.add_argument(
        "--pool-idle-timeout",
        type=float,
        default=1.0,
        help="seconds an idle connection to the server is kept for reuse; keep it below the "
        "server's own keep-alive timeout (uvicorn and Node: 5 s, gunicorn: 2 s)",
    )
    parser.add_argument("--audit", help="append one JSON line per relay decision here")
    parser.add_argument(
        "--record",
        metavar="FILE",
        help="Write a redacted recording of the traffic (JSON lines). Shadow mode only: "
        "needs --shadow, no --passthrough and no --retry auto (a recording relay never acts).",
    )
    parser.add_argument(
        "--record-provenance",
        choices=[Provenance.LOCAL_DEVELOPMENT.value, Provenance.REAL_CAPTURE.value],
        default=Provenance.LOCAL_DEVELOPMENT.value,
        help="Provenance written into the recording (default: local_development).",
    )
    parser.add_argument(
        "--record-redaction",
        choices=[m.value for m in RecordRedaction],
        default=RecordRedaction.MASK.value,
        help="mask (default): persist no free-form values; secrets_only: drop credentials only.",
    )
    parser.add_argument(
        "--record-mask-numbers",
        action="store_true",
        help="Mask every user-typeable number (always on for real_capture).",
    )
    parser.add_argument(
        "--upstream",
        dest="upstream_option",
        metavar="URL",
        help="the MCP server's Streamable HTTP endpoint URL",
    )
    parser.add_argument(
        "upstream",
        nargs="?",
        help="the endpoint URL, positionally (as --upstream; the older form)",
    )
    return parser


def parse_args(
    parser: argparse.ArgumentParser, argv: list[str] | None = None
) -> argparse.Namespace:
    """Parse ``argv``: the upstream URL comes from ``--upstream`` or the positional, once."""
    args = parser.parse_args(argv)
    option, positional = args.upstream_option, args.upstream
    if option is not None and positional is not None and option != positional:
        parser.error("give the upstream URL once: --upstream URL or the positional, not both")
    args.upstream = option if option is not None else positional
    if args.upstream is None:
        parser.error("give the MCP server's endpoint: --upstream URL")
    if args.hold_resends is None and args.held_as != HELD_AS[0]:
        parser.error("--held-as needs --hold-resends")
    if args.hold_resends is None and args.hold_record is not None:
        parser.error("--hold-record needs --hold-resends")
    if args.hold_resends is not None:
        if args.hold_resends <= 0:
            parser.error("--hold-resends needs a positive number of seconds")
        effects = EffectPolicy.from_file(args.effects) if args.effects else EffectPolicy()
        if not effects.tools_declared(Effect.NON_IDEMPOTENT):
            parser.error("--hold-resends applies to tools declared non_idempotent in --effects")
    if args.record:
        if not args.shadow or args.passthrough:
            parser.error("--record is shadow-only: add --shadow (and drop --passthrough)")
        if args.retry != "off":
            parser.error(
                "--record records a relay that never acts: drop --retry auto (shadow mode "
                "alone does not stop the HTTP relay from resending)"
            )
        if (
            args.record_provenance == Provenance.REAL_CAPTURE.value
            and args.record_redaction != RecordRedaction.MASK.value
        ):
            parser.error("--record-provenance real_capture requires --record-redaction mask")
    return args


def main(argv: list[str] | None = None, *, prog: str | None = None) -> int:
    parser = build_parser(prog)
    args = parse_args(parser, argv)
    host, _, port = args.listen.rpartition(":")
    try:
        relay = Relay(args)
    except HoldRecordError as exc:
        parser.error(f"--hold-record: {exc}")
    # uvicorn shuts down gracefully on SIGINT/SIGTERM and then raises the signal again under
    # the handler it found. A no-op handler here lets main() return after that shutdown, so a
    # caller can finish (``stateguard capture http`` writes its bundle then).
    stops = (signal.SIGINT, signal.SIGTERM)
    previous = {stop: signal.getsignal(stop) for stop in stops}
    for stop in stops:
        signal.signal(stop, lambda *_: None)
    try:
        uvicorn.run(
            build_app(relay, args.path),
            host=host or "127.0.0.1",
            port=int(port),
            log_level="warning",
            lifespan="on",
        )
    finally:
        for stop, handler in previous.items():
            signal.signal(stop, handler)
        relay.close_recording()  # idempotent: the lifespan's shutdown closed it already
    return 0


if __name__ == "__main__":
    sys.exit(main())
