"""
A StateGuard relay for MCP over stdio -- no MCP SDK required.

Put it where an MCP client expects a server command::

    python examples/mcp/stdio_proxy.py [--shadow] [--audit FILE] -- python my_server.py

It launches the real server, and every message passes through it verbatim,
byte for byte, except three it acts on:

``tools/list`` responses (and their pages)
    Collected with ``ToolListAccumulator`` and synced into a
    ``ToolRegistry``, so the relay always holds the server's current
    definitions. The responses themselves still reach the client untouched.
``notifications/tools/list_changed``
    Passed on, and the relay re-lists the tools itself -- with request ids
    in its own namespace, whose responses it consumes -- so validation never
    continues against a listing the server has replaced. Calls that arrive
    while the refresh is in flight wait for it.
``tools/call`` requests
    Validated against the tool's *current* schema. Before the relay changes
    or blocks a call it re-lists the tools and decides again (see below). ``FORWARD`` sends the
    original request, with only ``params.arguments`` replaced when it was
    repaired; ``HOLD`` (shadow) sends it unchanged; ``ESCALATE`` / ``REFUSE``
    are answered by the relay with a ``CallToolResult`` carrying
    ``isError: true`` and the reason, and never reach the server.

The relay's own requests respect the session
--------------------------------------------
The relay sends a request of its own (``tools/list``) only once the MCP
session allows it, and it learns that from the *server's* answers, never
from what the client merely tries: an SDK may probe the stateless protocol
(``server/discover``) and fall back to ``initialize`` when the server does not
speak it. Under the initialize protocol the session is usable once the
server has answered the client's ``initialize`` and the client's
``notifications/initialized`` has reached that server process (or it calls a
tool without having sent one: some clients leave it out); under the stateless
one, once the server has answered a request carrying a protocol version, or
the client calls a tool with one: it does not do that to try things out, and
the call needs the listing. Until then a listing is deferred
(``tools_list_deferred``), never sent. After a restart the same rule holds for
the new process: the replayed handshake comes first.

Never acting on a stale listing
-------------------------------
Under protocol 2026-07-28 a server announces ``tools/list_changed`` only on
``subscriptions/listen`` streams, which the relay does not hold -- so the
relay cannot rely on hearing that a schema changed. Validating against a
listing the server has replaced would refuse calls that are now valid, or
"repair" them back into the old shape.

So the relay never *intervenes* (repairs, refuses, escalates -- anything but
forwarding the call unchanged) on a listing it has not just confirmed: it
sends its own ``tools/list``, waits for a listing that was requested after
the call arrived, and decides again on that. A call that passes unchanged
needs no refresh -- the server decides it either way. If no fresh listing
arrives in time, the call is forwarded unchanged. ``--no-listing-refresh``
turns this off (one fewer round trip per intervention, at the risk above).
That risk is measured (Phase 1 A1): with a listing the server had since
changed, the relay "repaired" correct calls into the stale schema -- 12/12
failed on two servers, and on one (mcp-server-sqlite) all 12 were answered
success without writing. Keep the refresh on unless the server's tools never
change during a session.

Execution state
---------------
Every client request is recorded in an ``InvocationLedger``: pending, sent,
completed, answered by the relay, or **unknown** -- sent, and no answer is
coming. The relay uses it, in auto mode, for two things only:

* **Never two answers for one request.** A second response for a request
  that was already answered (or already resolved as unknown) is dropped and
  logged; the first is the client's.
* **Never silence instead of an answer.** If the server's pipe closes, every
  request in flight gets an explicit JSON-RPC error saying the outcome is
  unknown -- it **may or may not have executed** -- instead of no answer at
  all. ``--call-deadline SECONDS`` (off by default: a long-running tool is
  not a failure) is when to try again: see ``--deadline-scope``. The relay
  never claims a call failed or succeeded when it does not know.

Retry
-----
A call that *knowingly* failed (a tool error) is sent again only when the
operator has declared the tool READ_ONLY or IDEMPOTENT (``--effects FILE``),
and only with ``--retry auto``. The rule is ``decide_retry``: never after an
authorization or protocol error, never past the attempt budget (one retry),
never for a tool not declared safe to repeat, and **never after an unknown
outcome** (no answer by the deadline, or the connection lost with the
request in flight) -- that is escalated as "outcome unknown" and never
re-sent. Tool annotations (``readOnlyHint`` ...) are recorded as hints and
never decide anything. The default, ``--retry shadow``, logs every decision
and retries nothing.

One exception, for reads (with ``--retry auto``; ``--no-reread-unknown``
turns it off): a call whose outcome is unknown **and whose tool the operator
declared READ_ONLY** is requested once more. A read repeats no side effect,
so this is a new read, never the replay of an effect. After a deadline it
goes to the same server, and the client gets whichever answer comes first --
the original's late success or the re-read's -- and never both. After a lost
connection it waits (bounded) for the restarted server, and goes only to a
server whose own tool listing has been synced. When no answer can come, the
client is answered "outcome unknown", as before. IDEMPOTENT, NON_IDEMPOTENT
and undeclared tools are never re-sent after an unknown outcome.

Idempotency keys (with ``--retry auto``; ``--no-idempotency-keys`` turns them
off) are the one way a *mutating* call is ever resent, and only to a server
that asks for them: a tool whose own listing carries ``_meta``
``io.stateguard/idempotency: {"version": 1}`` gets a key
(``io.stateguard/idempotencyKey`` in ``params._meta``) on every call, and
after an unknown outcome the same request, with the same key, is resent once
-- after a deadline to the same server, after a lost connection to the
restarted server (if its own listing still says so). A keyed call answered
with a tool error (``isError``) is resent the same way, within the retry
budget: if the server recorded that error it answers it again from its
record, and it executes only a key it never saw. The server answers a key it
has seen from its record and never executes it twice; a key it recorded but
never finished it answers "in doubt" -- unless its own recovery check proves
what that attempt did (``recovered``, or executed now because it never
acted) -- and the client is told "outcome unknown".
``stateguard.adapters.mcp.idempotency`` has the contract and a reference
store; ``stateguard.adapters.mcp.idempotency_sdk`` adapts it to the Python MCP
SDK. A server that advertises the capability and does not honour it can
duplicate effects: the advertisement is the server's promise.

Two opt-ins widen or narrow what that applies to, and neither is on by default:

* ``--trust-read-only-hints``: a tool the server annotates ``readOnlyHint:
  true`` counts as declared READ_ONLY unless ``--effects`` says otherwise --
  for a server the operator trusts (the specification calls annotations
  untrusted otherwise). A wrong hint would let a mutating call be re-sent, so
  this is the operator's statement of trust, recorded as ``source:
  server_hint`` in every retry decision. No other hint is ever trusted.
* ``--deadline-scope recoverable`` (the default since Phase 1 Session 4; the
  HTTP relay's deadline means the same): ``--call-deadline`` is when to try
  again, never a point at which a call still running is answered as failed.
  It applies only to calls the relay could resend (declared reads; calls with
  an honoured idempotency key), which are resent once at the deadline; the
  first answer of either attempt is the client's. Any other call waits for
  its answer, as without a deadline, so a slow but healthy mutation is never
  cut short into "outcome unknown" -- for such a call a deadline could only
  turn success into a failure. A call past its deadline is answered "outcome
  unknown" only once its server is replaced or gone for good, or after
  ``--answer-timeout`` (default 300 s). A keyed resend answered "still
  running" waits for the original; one answered "in doubt" waits one more
  deadline for the original's late answer.
* ``--deadline-scope all``: the deadline is a hard bound -- every request
  unanswered by then is answered "outcome unknown" (after one resend, for a
  call the relay could resend). The behaviour before Session 4.

Auth failures
-------------
Every error answer to a request is classified by
``stateguard.adapters.mcp.classify_response``, which applies only fixed,
documented rules. These are structured ``error.data`` fields (an HTTP
status of 401 / 403, or an RFC 6749 / 6750 OAuth code) and a few exact text
shapes (``401 Unauthorized``, ``HTTP 403``, ``error="invalid_token"``, a bare
``Unauthorized:``). No JSON-RPC code counts -- MCP has none for auth.

An authentication or authorization failure is logged as category K
(``auth_failure``, naming the rule that fired). It is **never retried**,
whatever the operator declared about the tool, and is delivered exactly as
the server sent it. StateGuard never touches credentials. A late answer to a
request already resolved "outcome unknown" is dropped unread: UNKNOWN stays
UNKNOWN.

Server restart (opt-in)
-----------------------
With ``--restart N`` the relay restarts a server process that exits, at most
N times in a row, and only when it is safe. The limit is for a server that
crashes again and again: once a restarted one has been up for a minute, the
count starts anew, so a session that runs for days outlives more than N
crashes.

* **Idle death** (nothing in flight): the server is restarted, the
  ``initialize`` handshake is replayed on the client's behalf if the session
  used one (the relay checks the new server agrees on the protocol version),
  and the tool list is fetched again -- the old listing is not trusted for the
  new process.
* **Requests in flight** may have executed. Each is answered "outcome
  unknown" and **never re-sent** to the new server. By default
  (``--restart-policy idle-only``) the relay then does *not* restart: an
  exited stdio server may leave work running, and starting a second one
  beside it is not something the relay can prove safe.
  ``--restart-policy after-unknown`` restarts anyway, after every in-flight
  request has been answered "outcome unknown". When every request in flight
  is a call to a tool declared READ_ONLY and re-reads are on, idle-only
  restarts too: reads left running beside a new server change nothing, and
  each one is re-read on the new server (see Retry).
* A request that arrives while the server is being restarted waits for it
  (bounded); one that cannot be sent is answered "not sent" -- it certainly
  did not execute. When the restart budget is spent, every later request is
  answered that way, and the audit log says why.
* A ``tools/call`` is decided only against a server whose link is up and --
  after a restart -- whose own tool listing has been synced; until then it
  waits (``call_gated``). If the restarted server cannot list its tools, the
  call is answered "not sent", never forwarded unvalidated. Every decision
  is bound to the server generation it was made against and written only to
  that generation: if the server is lost in between, the call is gated and
  decided again (``call_regated``). Retries likewise never cross a restart.

When the server is gone for good (restart off, refused, or the budget spent)
the relay stops, as a relay without StateGuard would: the client sees its
server process end. Requests waiting for a restart are answered "not sent"
first.

Shadow mode never restarts anything; it logs what it would have done.

Results are never touched, except that the answer to a retried call carries
the client's request id, and with ``--fix-answers`` (``stateguard.answers``), which
puts an answer that breaks the tool's promise in a form the client does not throw
away. They are *checked* (``check_tool_result``): a
result that is not a ``CallToolResult``, or whose ``structuredContent``
breaks the tool's ``outputSchema``, is logged as category H -- and delivered
exactly as the server sent it. A response from the server is written to the
client as the exact bytes the server produced.

Reconciliation (opt-in, embedded use only): observe, or escalate -- never resend
---------------------------------------------------------------------------------
An effects-file entry may carry a ``reconcile`` block: read-only probes that
check an operator-declared *predicate* (``stateguard.adapters.mcp.reconcile``
has the format; ``docs/runtime/RECONCILIATION_CONTRACT_V2.md`` the contract).
When such a call's outcome becomes UNKNOWN because the server's connection
closed, and the relay is restarting the server, the client's answer is held
while the relay waits for the restart. Probes run against the **restarted**
server only if that restart reported ``TerminationEvidence.scope_ended(...)``
naming the executor the call was sent to -- an assertion by the embedder that
every process and thread that could execute it ran inside a scope it confirmed
ended. Otherwise nothing is probed and the postcondition is ``undetermined``.

The standard entry point (``main``) can only reap its direct child, which does
not show that detached descendants (or external systems) stopped. So ``main``
**refuses** an effects file with ``reconcile`` blocks at startup. Reconciliation
is available only to an embedding whose restart factory can make that
assertion (an in-process server, a container or VM it awaited).

The client is answered "outcome unknown" (JSON-RPC ``-32000``, as before) with
the verdict in ``data``: ``io.stateguard/postcondition`` is
``observed_satisfied``, ``observed_not_satisfied`` or ``undetermined`` -- what
the probes saw, and when (``io.stateguard/observation``). Execution, attribution
(who caused it), durability (whether it still holds) and the operation's
outcome stay ``unknown`` / ``not_established`` in every case.

Nothing is ever resent. A deadline-expired request is not probed (its executor
may still run it), and shadow mode never probes. The ledger keeps the
execution state, result validity, postcondition, attribution and an
append-only reconciliation history apart; the audit log records each probe's
status and the verdict, never probe arguments or results.

Policy, stated rather than buried
---------------------------------
The relay sits in the call path, so it **fails open**: whenever StateGuard
cannot decide, the call goes to the server exactly as the client sent it --
the behaviour the client would have had with no relay at all.

* A call to a tool the relay has no definition for is forwarded unvalidated
  -- whether the tool exists is the server's question, and it will answer it.
* A call to a tool whose schema StateGuard cannot read is forwarded
  unvalidated by default (``--unreadable forward``). ``--unreadable refuse``
  blocks such calls instead; that is a deliberate fail-closed choice, and it
  blocks calls the server may well accept.
* An internal StateGuard error -- an exception, or the forwarding gate
  rejecting StateGuard's own payload -- forwards the original call and is
  logged as ``category: "Z"`` (StateGuard-induced). It never turns into an
  error the client sees, and never stops the relay.
* ``--passthrough`` turns StateGuard off entirely: a byte relay, the
  baseline every measurement is compared against.

Audit log
---------
One JSON object per line (``--audit FILE``; stderr by default): every
listing sync (added / removed / updated / breaking, description changes) and
every call decision (action, what auto mode would do, the reason, and the
field decisions -- paths, kinds and trust, never argument values).

Recording (opt-in)
------------------
``--record FILE`` writes every line in all four directions, every audit
event and the server generation to a redacted, versioned recording
(``stateguard.adapters.mcp.recording``) that the replay benchmark reads.
Redaction runs before anything is written. Recording observes only: the
taps sit *after* a write succeeded or *after* a line was read, so they
cannot add, drop, delay past the write, or reorder a message. A recorder
that fails stops recording, the audit log says so once
(``recording_stopped``), and the traffic carries on exactly as without it.
``--record-provenance`` (default ``local_development``) is written into the
file; claim ``real_capture`` only for real use. ``real_capture`` is
shadow-only and mask-only: the relay refuses to start otherwise, and refuses
a real-capture recorder in auto or passthrough mode. In shadow mode the
``call`` audit event's ``would_modify`` says whether auto mode would have
changed or refused the call -- a proposal, never what was sent.

Scope
-----
An example of where StateGuard sits on the wire, kept small enough to read:
one server process at a time, no timeouts beyond the listing wait and the
opt-in call deadline. MCP's stdio transport is newline-delimited JSON-RPC,
which is all this parses.
"""

from __future__ import annotations

import argparse
import contextlib
import itertools
import json
import os
import queue
import secrets
import shutil
import subprocess
import sys
import threading
import time
from collections import Counter, OrderedDict
from collections.abc import Callable, Iterator, Mapping
from dataclasses import replace
from datetime import UTC, datetime
from operator import itemgetter
from pathlib import Path
from typing import IO, Any, NamedTuple, NoReturn

from stateguard import ContractGuard, bridge, memory, names, near, stateless, usage
from stateguard.activity import Activity, is_off
from stateguard.adapters.mcp import (
    Effect,
    EffectDeclaration,
    EffectPolicy,
    ExecutionState,
    FailureClassification,
    ForwardingInvariantError,
    Invocation,
    InvocationLedger,
    MalformedMessageError,
    Observed,
    Postcondition,
    ReconcileConfigError,
    ReconcilePolicy,
    ResponseDisposition,
    ResultValidity,
    ToolCallOutcome,
    ToolCallRequest,
    ToolListAccumulator,
    ToolNotFoundError,
    ToolRegistry,
    ToolSchemaUnusableError,
    check_tool_result,
    classify_response,
    decide_retry,
    forward_message,
    refusal_response,
)
from stateguard.adapters.mcp.effects import KEYED_MAX_ATTEMPTS
from stateguard.adapters.mcp.executor_scope import (
    PidNamespaceScope,
    ScopeError,
    check_pid_namespace_capability,
)
from stateguard.adapters.mcp.hold_record import HoldRecordError
from stateguard.adapters.mcp.idempotency import (
    Outcome,
    call_key,
    new_key,
    not_executed_outcome,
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
    DEEP,
    INVALID_PARAMS,
    JSONRPC_VERSION,
    PROTOCOL_VERSION_META_KEY,
    TOOLS_CALL,
    TOOLS_LIST,
    TOOLS_LIST_CHANGED,
    asks_client,
    is_conformant_response,
    is_notification,
    is_request,
    is_response,
    read_anyway,
    request_id,
    tool_error_response,
)
from stateguard.adapters.mcp.jsonrpc import intervenes as _intervenes
from stateguard.adapters.mcp.jsonrpc import proposal as _proposal
from stateguard.adapters.mcp.lost_reply import lost_reply, reports_failure
from stateguard.adapters.mcp.payload import same_json
from stateguard.adapters.mcp.reconcile import (
    DISCOVERY_BUDGET_SECONDS,
    TERMINATION_WAIT_SECONDS,
    ProbeObservation,
    ProbeStatus,
    ReconcileSpec,
    TerminationEvidence,
    Verdict,
    bind_probes,
    decide,
    executor_identity,
    observe,
    probe_tool_problem,
)
from stateguard.adapters.mcp.recording import Direction, Provenance, Recorder, RedactionPolicy
from stateguard.adapters.mcp.recording import RedactionMode as RecordRedaction
from stateguard.adapters.mcp.registry import RegisteredTool
from stateguard.adapters.mcp.resend_guard import (
    HELD_AS,
    Held,
    Keyed,
    ResendGuard,
    first_answer,
    held_back_response,
    held_response,
    hinted_write,
    look_first,
    resend_ignore_paths,
    resend_keys,
    safe_again,
    with_doubt,
    with_note,
)
from stateguard.answers import fitted
from stateguard.approvals import READ, WRITE, Approvals
from stateguard.changes import server_id
from stateguard.core.models.config import GuardConfig, RepairMode
from stateguard.core.paths import nests_deeper_than
from stateguard.known import Known, decides, identify
from stateguard.lock import Locked, LockError, entry, find
from stateguard.relay import keys as relay_keys
from stateguard.relay.ending import Ending

#: Prefix for the ids of the relay's own requests. Their responses are matched
#: by the exact ids the relay issued (never by this prefix), so a client may use
#: any id, including one that starts with it; an issued id is never one a
#: client has already used.
OWN_ID_PREFIX = "stateguard-relay:"
#: Ids of retried tools/call attempts; their answers go to the client under its own id.
RETRY_ID_PREFIX = "stateguard-retry:"
#: Id prefix of the ``initialize`` the relay replays to a restarted server.
REINIT_ID_PREFIX = f"{OWN_ID_PREFIX}init-"
#: Ids of reconciliation probes (relay-owned, read-only tools/call requests).
#: Each relay adds a random per-session nonce; a response is only treated as a
#: probe's when its id is exactly one the relay issued (see _take_probe_response).
RECONCILE_ID_PREFIX = "stateguard-reconcile:"
#: How long a stopping relay waits for reconciliation answers already being
#: written. Past it, each one still unwritten is logged as unconfirmed.
RECONCILE_STOP_WAIT_SECONDS = 2.0
#: Settled probe ids remembered (late or duplicate answers are dropped, not relayed).
SETTLED_PROBES_KEPT = 4096
#: How long a client request waits for a restarting server before it is
#: answered "not sent".
RECONNECT_WAIT_SECONDS = 10.0

#: Looks remembered, for calls whose outcome is open (``--hold-hinted``).
LOOKS_KEPT = 4096
#: A server that was up this long has recovered: the restarts before it no longer count.
RESTART_RECOVERED_SECONDS = 60.0

#: Link to the server process: up, being restarted, or gone for good.
LINK_UP, LINK_RESTARTING, LINK_DOWN = "up", "restarting", "down"


class _ServerChangedError(Exception):
    """The server was lost while a call was being decided: decide again."""


class Restarted(NamedTuple):
    """
    What a restart factory may return: the new server's pipes; what the restart
    established about the *replaced* server's executor; and the new server's
    executor identity (which a later ``scope_ended`` must name). A plain
    ``(stdin, stdout)`` pair is still accepted for restarts; it reports no
    termination evidence and no identity, so reconciliation never probes after it.
    """

    stdin: IO[bytes]
    stdout: IO[bytes]
    termination: TerminationEvidence
    executor: str | None = None


def _restarted(result: Any) -> Restarted:
    if isinstance(result, Restarted):
        if not isinstance(result.termination, TerminationEvidence):
            raise TypeError("Restarted.termination must be a TerminationEvidence")
        return result
    if isinstance(result, tuple) and len(result) == 2:
        return Restarted(result[0], result[1], TerminationEvidence.not_reported())
    raise TypeError("a restart factory returns (stdin, stdout) or Restarted(...)")


#: How long a tools/call waits for a listing in flight before it is
#: validated against what the relay has (and the audit log says so).
LISTING_WAIT_SECONDS = 10.0


class StdioRelay:
    def __init__(
        self,
        guard: ContractGuard,
        client_in: IO[bytes],
        client_out: IO[bytes],
        server_in: IO[bytes],
        server_out: IO[bytes],
        audit: IO[str],
        *,
        unreadable: str = "forward",
        passthrough: bool = False,
        refresh_before_intervening: bool = True,
        call_deadline: float | None = None,
        effects: EffectPolicy | None = None,
        retry: str = "shadow",
        restart: Callable[[], tuple[IO[bytes], IO[bytes]] | Restarted] | None = None,
        max_restarts: int = 0,
        restart_policy: str = "idle-only",
        restart_backoff: float = 0.1,
        recorder: Recorder | None = None,
        reconcile: ReconcilePolicy | None = None,
        executor: str | None = None,
        reread_unknown: bool = False,
        trust_read_only_hints: bool = False,
        deadline_scope: str = "recoverable",
        idempotency_keys: bool = False,
        answer_timeout: float = 300.0,
        expected_keyed: tuple[str, ...] = (),
        serialize_tools: tuple[str, ...] = (),
        serialize_wait: float = 30.0,
        resend_guard: ResendGuard | None = None,
        held_as: str = HELD_AS[0],
        hold_hinted: bool = False,
        hold_named: bool = False,
        hold_near: bool = False,
        bridged: bool = False,
        activity: Activity | None = None,
        known: Known | None = None,
        pause_changed: list[str] | None = None,
        locked: tuple[Path, str] | None = None,
        fix_answers: bool = False,
    ) -> None:
        #: --fix-answers: an answer that the client would throw away is put in the promised form.
        self._fix_answers = fix_answers
        #: What stateguard.known has on record about this server, for tools it leaves undecided.
        self._known = known
        #: The server is reached by URL, through stateguard.bridge: its errors say what is known.
        self._bridged = bridged
        self.registry = ToolRegistry(guard)
        #: How often each audit event was logged, by name only (stateguard.usage reads it).
        self.tally: Counter[str] = Counter()
        #: What the person using this server can look up later (``stateguard summary``).
        self._activity = activity
        #: --pause-changed: what a person has approved, for the server that this command starts.
        self._tells_changes = False  # the client expects to hear when the tools change
        self._approvals: Approvals | Locked | None = None
        if locked is not None:  # --locked: what is in the project's file, for the server so called
            self._approvals = Locked(*locked, self._reads_or_writes)
        elif pause_changed is not None:
            self._approvals = Approvals(pause_changed, self._reads_or_writes)
        self._server_name = "unnamed server"
        # --hold-resends: a client's identical re-send of a declared non_idempotent call that
        # may already have run is answered "not sent" (stateguard.adapters.mcp.resend_guard).
        self._resend_guard = resend_guard
        #: Calls sent on with the key of the call they repeat, not the one the client gave.
        self._rekeyed: OrderedDict[Any, Keyed] = OrderedDict()
        self._hold_hinted = resend_guard is not None and hold_hinted
        self._hold_named = self._hold_hinted and hold_named
        self._hints_late = False  # the listing did not come in time once
        self._hold_near = resend_guard is not None and hold_near
        if resend_guard is not None and hold_near:
            resend_guard.near = self._near
            resend_guard.looked = self._looked
            resend_guard.look_settles_near = self._near_settles
        if resend_guard is not None and hold_hinted:
            resend_guard.hinted = self._hinted_write
            resend_guard.hinted_key = self._known_key
            resend_guard.promised = self._promised
            resend_guard.looked = self._looked
            resend_guard.look_settles = self._look_settles
            if known is not None:
                resend_guard.repeats = known.repeats
        #: The calls of read-only tools that got a real answer: the tool and what the call named,
        #: with the time of the last one.
        self._looks: OrderedDict[tuple[str, tuple[tuple[str, frozenset[str]], ...]], float]
        self._looks = OrderedDict()
        self._looks_lock = threading.Lock()  # noted by one pump, asked by the other
        if resend_guard is not None:
            resend_guard.on_record_error = lambda exc: self._log(
                "hold_record_failed", category="D", error=repr(exc)
            )
        self._held_as = held_as  # --held-as: the form of that answer
        # --serialize-tools (Phase 2 S4.3): calls to these tools share one lane and go to the
        # server one at a time. The next waits until the server has answered every request
        # the previous one put on the wire, or the relay has reaped that server process, and
        # until the previous client request has its one answer (so a resend of it is never
        # beside the next). A call still waiting after serialize_wait seconds is answered
        # "not sent": it was never written, so it certainly did not run.
        self._serial_tools = frozenset(serialize_tools)
        self._serial_wait = serialize_wait
        self._lane = threading.Condition()
        self._lane_wire: dict[Any, int] = {}  # wire id -> server generation
        self._lane_clients: set[Any] = set()  # admitted client ids not yet answered
        self._lane_queue: queue.SimpleQueue[tuple[bytes, Any, Any]] = queue.SimpleQueue()
        self._lane_worker: threading.Thread | None = None
        # --keys auto: the tools the server was started to key. Each listing is checked
        # once per tool: a tool listed without the keys advertisement is logged (its calls
        # go unkeyed, as for any server that does not advertise keys).
        self._expected_keyed = expected_keyed
        self._keys_reported: set[str] = set()
        self._keys_missing_reported = False
        if (
            recorder is not None
            and getattr(recorder, "provenance", None) is Provenance.REAL_CAPTURE
            and (guard.config.mode is not RepairMode.SHADOW or passthrough)
        ):
            # Real traffic is captured in shadow mode only: StateGuard
            # observes and proposes; the client's payload is what is sent.
            raise ValueError(
                "a real_capture recording requires shadow mode (not auto, not passthrough)"
            )
        # Observes only; see "Recording" in the module docstring.
        self._recorder = recorder
        self._recording_reported = False
        self._client_in, self._client_out = client_in, client_out
        self._server_in, self._server_out = server_in, server_out
        self._audit = audit
        self._unreadable = unreadable
        # The kill switch: relay bytes, decide nothing, learn nothing.
        self._passthrough = passthrough
        self._refresh_before_intervening = refresh_before_intervening
        self.ledger = InvocationLedger()
        self._call_deadline = call_deadline
        self._effects = effects if effects is not None else EffectPolicy()
        if retry not in ("off", "shadow", "auto"):
            raise ValueError(f"retry must be off, shadow or auto, got {retry!r}")
        # Shadow mode never acts, whatever the retry setting.
        self._retry_mode = "shadow" if guard.config.mode is RepairMode.SHADOW else retry
        self._retry_ids = (f"{RETRY_ID_PREFIX}{n}" for n in itertools.count(1))
        # client id -> (payload, tool, server generation it was decided against)
        self._calls: dict[Any, tuple[bytes, str | None, int]] = {}
        #: S4.1: client id -> (the client's own line, tool, generation) for a call forwarded
        #: changed (repaired), until its first answer: a rejected repair falls back to it.
        self._repaired: dict[Any, tuple[bytes, str | None, int]] = {}
        self._attempts: dict[Any, int] = {}  # client id -> attempts sent
        #: client ids resent after an attempt whose outcome is unknown (D15).
        self._in_doubt: set[Any] = set()
        self._inv: dict[Any, str] = {}  # client id -> the token pairing its open and record
        #: client id -> attempts, once forgotten and until its invocation record is written.
        self._spent_attempts: OrderedDict[Any, int] = OrderedDict()
        self._client_of: dict[Any, Any] = {}  # retry id -> client id
        self._retry_lock = threading.Lock()
        # Re-read an unknown outcome of a tool declared READ_ONLY (decide_retry).
        self._reread_unknown = reread_unknown
        # Opt-in: the server's readOnlyHint counts as a READ_ONLY declaration.
        self._trust_read_only_hints = trust_read_only_hints
        if deadline_scope not in ("all", "recoverable"):
            raise ValueError(f"deadline_scope must be all or recoverable, got {deadline_scope!r}")
        # "recoverable" (the default): the call deadline is when to try again. It
        # applies only to calls the relay would resend (declared reads, honoured
        # keys); others wait for their answer, as with no deadline at all. A call
        # resent at its deadline waits for the first answer of either attempt, and
        # is answered "unknown" only if its server is replaced or gone, or after
        # ``answer_timeout``. "all": the deadline is a hard bound on every call.
        self._deadline_scope = deadline_scope
        self._answer_timeout = answer_timeout
        #: client id -> (when its deadline passed, the server generation it ran on): calls
        #: past their deadline still waiting for an answer ("recoverable" scope).
        self._awaiting: dict[Any, tuple[float, int]] = {}
        # Idempotency keys (stateguard.adapters.mcp.idempotency): added to calls
        # to tools whose server says it honours them; such a call may be
        # resent once, with the same key, after an unknown outcome.
        self._idempotency_keys = idempotency_keys
        # id key -> {"state": "held" | "answered", "invocation": ...}: re-reads
        # waiting for a restarted server. Only the path that moves one from
        # held to answered may answer it (under _retry_lock).
        self._pending_rereads: dict[str, dict[str, Any]] = {}
        self._stopped = threading.Event()
        if restart_policy not in ("idle-only", "after-unknown"):
            raise ValueError(
                f"restart_policy must be idle-only or after-unknown, got {restart_policy!r}"
            )
        # Restart: a factory for a fresh (server stdin, server stdout) pair.
        self._restart = restart if max_restarts > 0 else None
        self._max_restarts = max_restarts
        self._restart_policy = restart_policy
        self._restart_backoff = restart_backoff
        self._restarts = 0  # in a row: see _on_server_lost
        self._up_since: float | None = time.monotonic()  # None while there is no server to use
        # generation -> what the restart that replaced it established about its
        # executor (guarded by _link_cond). Reconciliation reads its origin's.
        self._termination: dict[int, TerminationEvidence] = {}
        # generation -> the embedder's identity for its executor (None: none
        # given, or rejected). A scope_ended assertion must name this identity.
        self._executors: dict[int, str | None] = {}
        self._executor_names: set[str] = set()
        self.generation = 0
        self._link = LINK_UP
        self._link_cond = threading.Condition()
        #: Client requests waiting for a restart to finish, or being answered here.
        self._link_waiters = 0
        self._client_gone = False  # the client closed its side: nothing to restart for
        # The client's initialize, replayed to a restarted server.
        self._client_init: dict[str, Any] | None = None
        self._client_init_id: Any = None
        self._told_instructions = False
        self._client_initialized = False
        self._negotiated_version: str | None = None
        self._reinit_id: str | None = None
        # Freshness: every relay-initiated listing gets an epoch. A call may
        # only be intervened on after a listing whose epoch began after the
        # call arrived has completed -- an older listing in flight cannot
        # vouch for the server's state now.
        self._epoch_counter = itertools.count(1)
        self._epoch_of: dict[Any, int] = {}  # own request id -> epoch
        self._first_page_ids: set[Any] = set()
        self._chain_epoch = 0  # epoch of the listing being accumulated
        self._fresh_epoch = 0  # newest epoch whose listing completed
        self._failed_epochs: set[int] = set()
        # Epochs whose listing could never be answered: unsent, or requested
        # from a server that died. Distinct from a live server's error answer.
        self._lost_epochs: set[int] = set()
        # The generation whose tools the registry holds, and the epoch of the
        # listing a restarted server was asked for. A call is decided against
        # a restarted server only once its own listing has been synced.
        self._synced_generation = -1
        self._discovery_epoch: int | None = None
        self._listing_done = threading.Condition()
        self._client_lists = ToolListAccumulator()
        self._own_lists = ToolListAccumulator()
        self._own_ids = (f"{OWN_ID_PREFIX}{n}" for n in itertools.count(1))
        self._listing_ready = threading.Event()
        # Protocol revisions without an initialize handshake (2026-07-28 on)
        # put the version on every request, in params._meta. The relay's own
        # requests must say the same, or the server reads them as another
        # protocol version entirely.
        self._protocol_meta: dict[str, Any] = {}
        self._listed = False
        # The session's lifecycle, learnt from the server's answers -- never
        # from what the client merely tries (an SDK may probe the stateless
        # protocol, then fall back to the initialize handshake):
        #   None      unknown: the relay sends nothing of its own;
        #   "legacy"  the server answered the client's initialize;
        #   "modern"  the server answered a request that carried a protocol
        #             version (2026-07-28 on: every request stands alone).
        self._era: str | None = None
        # Legacy only: notifications/initialized reached *this* server process.
        self._handshake_done = False
        # Until the era is known: client request id -> the protocol _meta it carried.
        self._versioned: dict[str, dict[str, Any]] = {}
        # True from tools/list_changed until a refresh succeeds: calls made
        # meanwhile are validated against the last listing, and say so.
        self._listing_stale = False
        # Shadow observes; it never blocks. That holds for the paths that are
        # not outcomes too -- an unreadable schema, an internal error.
        self._shadow = guard.config.mode is RepairMode.SHADOW
        self._to_client, self._to_server, self._to_audit = (threading.Lock() for _ in range(3))
        # Reconciliation (opt-in): operator-declared read-only probes for a
        # request whose outcome is UNKNOWN. Verified, or escalated; never resent.
        self._reconcile = reconcile if reconcile is not None and len(reconcile) else None
        self._reconcile_lock = threading.Lock()
        # Signalled whenever a pending reconciliation is answered (or fails to be).
        self._reconcile_cond = threading.Condition(self._reconcile_lock)
        # id key -> pending; each has "state": held -> answering -> (removed).
        # Only the path that moves it from held to answering may answer it.
        self._pending_reconcile: dict[str, dict[str, Any]] = {}
        # probe request id -> [answered event, response or None, generation]:
        # the probes issued and still awaited. Exact ids only.
        self._probe_waiters: dict[str, list[Any]] = {}
        # probe request id -> "answered" | "expired": issued, no longer awaited.
        self._settled_probes: OrderedDict[str, str] = OrderedDict()
        nonce = secrets.token_hex(8)
        self._probe_ids = (f"{RECONCILE_ID_PREFIX}{nonce}:{n}" for n in itertools.count(1))
        # Relay-owned tools/list ids that were answered or abandoned: a late or
        # duplicate answer to one is dropped, never treated as the client's.
        self._settled_own: OrderedDict[str, None] = OrderedDict()
        self._name_executor(0, executor)

    # -- plumbing ------------------------------------------------------------

    def _send(
        self,
        stream: IO[bytes],
        lock: threading.Lock,
        line: bytes,
        message: Any = None,
    ) -> None:
        """
        Write *line*. To the client, a response for a relayed request (*message*, the line
        parsed, when the caller has it) also gets that request's one ``invocation`` record.
        """
        with lock:
            try:
                stream.write(line if line.endswith(b"\n") else line + b"\n")
                stream.flush()
            except ValueError as exc:  # closed by the other side's shutdown
                raise BrokenPipeError(str(exc)) from exc
            if stream is self._client_out:
                self._tap(Direction.RELAY_TO_CLIENT, line)  # written: now it happened
        if stream is self._client_out and is_response(message):
            self._record_invocation(message.get("id"), message)
        if stream is self._client_out and self._lane_clients:
            parsed = message if message is not None else _parse(line)
            if is_response(parsed) and _hashable(parsed.get("id")):
                with self._lane:
                    if parsed["id"] in self._lane_clients:
                        self._lane_clients.discard(parsed["id"])
                        self._lane.notify_all()

    def _record_invocation(
        self, identifier: Any, message: dict[str, Any] | None, *, kind: str | None = None
    ) -> None:
        """
        One ``invocation`` audit record per relayed request, when its client is sent its one
        answer (``stateguard.adapters.mcp.incidence``): no arguments, results or text. Its
        faults come from the ledger: why the request went UNKNOWN, if it did, and whether it
        was sent again. Never raises: a record never breaks a call.
        """
        try:
            if not _hashable(identifier):
                return
            invocation = self.ledger.mark_recorded(identifier)
            if invocation is None:
                return  # an id the relay never relayed (or already recorded)
            if invocation.method == TOOLS_CALL:
                self.tally["tool_call"] += 1
            faults: list[str] = []
            if ExecutionState.UNKNOWN in invocation.history:
                faults.append(invocation.unknown_reason or "unknown")
            with self._retry_lock:
                attempts = self._attempts.get(identifier) or self._spent_attempts.pop(identifier, 1)
            if attempts > 1 and not faults:
                faults.append("resent")
            outcome = None
            if kind is None:
                kind, outcome = resolution(message)
                kind = with_faults(kind, faults)
            # The audit log only: a recording (T13) stays deterministic, and its redaction
            # would only mask these fields.
            self._audit_only(
                INVOCATION_EVENT,
                inv=self._inv.pop(identifier, None),
                id=identifier,
                method=invocation.method,
                tool=invocation.tool if invocation.method == "tools/call" else None,
                attempts=attempts,
                faults=faults,
                resolution=kind,
                server_outcome=outcome,
                **({"tool_error": True} if _is_tool_error(message) else {}),
                ms=round((time.monotonic() - invocation.received_at) * 1000),
            )
        except Exception as exc:  # noqa: BLE001 -- fail open
            self._internal_error("invocation record", exc)

    def _send_server(self, line: bytes) -> None:
        """Write to the *current* server process (the stream is swapped on restart)."""
        with self._to_server:
            self._write_server(line)

    def _write_server(self, line: bytes) -> None:
        """The write itself. Caller holds ``_to_server``."""
        stream = self._server_in
        try:
            stream.write(line if line.endswith(b"\n") else line + b"\n")
            stream.flush()
        except ValueError as exc:  # closed: the client left, or a restart replaced it
            raise BrokenPipeError(str(exc)) from exc
        self._tap(Direction.RELAY_TO_SERVER, line)

    def _send_json(self, stream: IO[bytes], lock: threading.Lock, message: Any) -> None:
        line = json.dumps(message, separators=(",", ":")).encode("utf-8")
        self._send(stream, lock, line, message)

    def _audit_only(self, event: str, **fields: Any) -> None:
        """An audit line that is not recorded (timing-dependent, e.g. ``invocation``)."""
        if self._activity is not None:
            self._activity.note(event, fields)
        with self._to_audit:
            self._audit.write(json.dumps({"event": event, **fields}, default=str) + "\n")
            self._audit.flush()

    def _log(self, event: str, **fields: Any) -> None:
        self.tally[event] += 1
        self._audit_only(event, **fields)
        recorder = self._recorder
        if recorder is not None:
            try:
                recorder.audit({"event": event, **fields})
            except Exception:  # noqa: BLE001 -- never; but a recorder never breaks a call
                self._recorder = None
            self._check_recorder(recorder)

    def _tap(self, direction: Direction, line: bytes) -> None:
        """Give one wire line to the recorder. Never raises, never alters *line*."""
        recorder = self._recorder
        if recorder is None:
            return
        try:
            recorder.message(direction, line, generation=self.generation)
        except Exception:  # noqa: BLE001 -- Recorder never raises; belt and braces
            self._recorder = None
        self._check_recorder(recorder)

    def _check_recorder(self, recorder: Recorder) -> None:
        """Say once, in the audit log, that recording stopped. The traffic is unaffected."""
        if self._recording_reported or (recorder.healthy and self._recorder is not None):
            return
        self._recording_reported = True
        self._recorder = None
        with contextlib.suppress(Exception), self._to_audit:
            self._audit.write(
                json.dumps(
                    {
                        "event": "recording_stopped",
                        "failures": list(recorder.failure_types),
                        "impact": "recording only; traffic continues unchanged",
                    }
                )
                + "\n"
            )
            self._audit.flush()

    def _session_ready(self) -> bool:
        """Whether the session allows a relay-owned request (see ``_era``)."""
        if self._era == "modern":
            return True
        return self._era == "legacy" and self._handshake_done

    def _discover_tools(self) -> None:
        """List this server's tools once the session allows it, and only once."""
        if not self._listed and self._session_ready():
            self._discovery_epoch = self._request_listing()

    def _request_listing(self, cursor: str | None = None, epoch: int | None = None) -> int:
        """
        Send a relay-owned ``tools/list`` (page); return its listing epoch.

        Never before the session is ready: a server still waiting for its
        initialize handshake rejects any other request, and the relay must
        not be the one breaking the protocol. Such a listing is deferred --
        its epoch fails at once, which callers already treat as "no fresh
        listing" -- and happens when the session becomes ready.
        """
        if not self._session_ready():
            with self._listing_done:
                epoch = next(self._epoch_counter) if epoch is None else epoch
            self._listed = False
            self._log("tools_list_deferred", category="D", reason="session not initialized")
            self._finish_epoch(epoch, ok=False)
            return epoch
        self._listed = True
        params: dict[str, Any] = {} if cursor is None else {"cursor": cursor}
        if self._protocol_meta:
            params["_meta"] = dict(self._protocol_meta)
        identifier = next(self._own_ids)
        while self.ledger.get(identifier) is not None:  # never an id a client has used
            identifier = next(self._own_ids)
        with self._listing_done:
            epoch = next(self._epoch_counter) if epoch is None else epoch
            self._epoch_of[identifier] = epoch
            if cursor is None:
                self._first_page_ids.add(identifier)
        message = {
            "jsonrpc": JSONRPC_VERSION,
            "id": identifier,
            "method": TOOLS_LIST,
            "params": params,
        }
        self._own_lists.observe_request(message)
        try:
            self._send_server(self._encode(message))
        except OSError as exc:
            self._log("tools_list_unsent", category="E", error=str(exc))
            with self._listing_done:
                self._lost_epochs.add(epoch)
            self._finish_epoch(epoch, ok=False)
        return epoch

    def _finish_epoch(self, epoch: int, *, ok: bool) -> None:
        with self._listing_done:
            if ok:
                self._fresh_epoch = max(self._fresh_epoch, epoch)
            else:
                self._failed_epochs.add(epoch)
            self._listing_done.notify_all()

    def _refresh_listing(self) -> str:
        """
        Re-list and wait for a listing requested *now*.

        ``"fresh"`` if one completed (a later epoch completing also counts --
        it was requested later still); ``"lost"`` if the server could not
        answer it -- the request was unsent, or the server died first;
        ``"failed"`` on a live server's error answer or after
        ``LISTING_WAIT_SECONDS``.
        """
        epoch = self._request_listing()
        with self._listing_done:
            self._listing_done.wait_for(
                lambda: self._fresh_epoch >= epoch or epoch in self._failed_epochs,
                timeout=LISTING_WAIT_SECONDS,
            )
            if self._fresh_epoch >= epoch:
                return "fresh"
            return "lost" if epoch in self._lost_epochs else "failed"

    def _sync(self, tools: list[Any], source: str) -> None:
        self._check_approved(tools)  # first: whatever else fails on this list, a pause does not
        report = self.registry.sync(tools)
        self._listing_stale = False
        with self._listing_done:
            # Only the current server's stream is read, so this listing is the
            # current generation's.
            self._synced_generation = self.generation
            self._listing_done.notify_all()
        self._log(
            "tools_synced",
            source=source,
            summary=report.to_dict()["summary"],
            changes=[
                {
                    "tool": str(c.key),
                    "kind": c.kind.value,
                    "breaking": c.breaking,
                    "description_changed": c.description_changed,
                    "state": c.current.state.value if c.current else None,
                }
                for c in report.changes
                if c.kind.value != "unchanged" or c.changed_fields
            ],
        )
        self._check_keys(tools)
        self._listing_ready.set()
        if self._activity is not None:
            self._activity.listed(tools)

    def _name_server(self, answer: Mapping[str, Any]) -> None:
        self._server_name = stateless.server_name(answer) or self._server_name

    def _check_approved(self, tools: list[Any]) -> None:
        """``--pause-changed``, ``--locked``: compare the list with what was approved, first."""
        if self._approvals is None:
            return
        try:
            for tool, new in self._approvals.listed(self._server_name, tools).items():
                self._log(
                    "tool_changed", category="D", tool=tool, changed=new.what, stops=new.stops
                )
        except Exception as exc:  # noqa: BLE001 -- fail open: nothing is paused
            self._internal_error("approved tools", exc)

    def _greeting(self, message: dict[str, Any]) -> dict[str, Any]:
        """*message*, what the server says of itself, with the general instructions as approved."""
        result = message.get("result")
        if self._approvals is None or not isinstance(result, dict):
            return message
        said = result.get("instructions")
        text = said if isinstance(said, str) else ""
        try:
            shown = self._approvals.general(stateless.server_name(result) or "", text)
        except Exception as exc:  # noqa: BLE001 -- fail open: they go on as they came
            self._internal_error("approved instructions", exc)
            return message
        if shown == text:
            return message
        if not self._told_instructions:  # a client can greet in two ways, one after the other
            self._told_instructions = True
            self._log("instructions_changed", category="D")
        return message if self._shadow else {**message, "result": {**result, "instructions": shown}}

    def _readable(self, line: bytes, message: Any) -> tuple[bytes, Any]:
        """
        *line* and *message*, which is what was read from it. If that is nothing, or nested very
        deep, and it is something that the server says of itself, both as a client may read them:
        nothing of that kind goes on unseen.
        """
        if message is not None and not (
            _about_itself(message) and nests_deeper_than(message, DEEP)
        ):
            return line, message
        found = read_anyway(line)
        if not _about_itself(found):
            return line, message
        return self._encode(found), found

    def _held_to(self, message: Any) -> Any:
        """
        *message*, from the server, with what it says of itself as somebody approved it. Goes by
        what is in it: a client may take an answer that the relay cannot match with a question.
        """
        if isinstance(message, list):
            shown = [self._held_to(one) if isinstance(one, dict) else one for one in message]
            same = all(one is was for one, was in zip(shown, message, strict=True))
            return message if same else shown
        if not isinstance(message, dict):
            return message
        identifier = request_id(message)
        asked = self.ledger.get(identifier) if _hashable(identifier) else None
        if asked is not None and asked.method == TOOLS_CALL:
            return message
        listed, greeted = _about_itself(message), asked is not None and asked.method in _GREETINGS
        if "tools" in listed:
            message = self._as_approved(message)
        if "instructions" in listed or greeted:
            message = self._greeting(message)
        return message

    def _as_approved(self, message: dict[str, Any]) -> dict[str, Any]:
        """*message*, a page of the tool list for the client, with changed tools as approved."""
        result = message.get("result")
        tools = result.get("tools") if isinstance(result, dict) else None
        if self._approvals is None or self._shadow or not isinstance(tools, list):
            return message
        try:
            shown = self._approvals.shown(tools)
        except Exception as exc:  # noqa: BLE001 -- fail open: the list goes on as it came
            self._internal_error("approved tools", exc)
            return message
        if shown == tools:
            return message
        return {**message, "result": {**message["result"], "tools": shown}}

    def _reads_or_writes(self, tool: Mapping[str, Any]) -> str | None:
        """Of a tool's definition, now or earlier: whose word counts is as for a repeat."""
        name, own = str(tool.get("name")), tool.get("annotations")
        declared = self._effects.of(name)
        if declared.source == "operator":
            return READ if declared.effect is Effect.READ_ONLY else WRITE
        hints = own if isinstance(own, Mapping) else None
        if self._known is not None:
            hints = self._known.hints(name, hints)
        if decides(hints):
            return READ if hints is not None and hints.get("readOnlyHint") is True else WRITE
        said = names.says(name) if self._hold_named else None
        return None if said is None else READ if said == names.READ else WRITE

    def _pause(self, request: ToolCallRequest) -> bytes | None:
        """The answer to a call of a tool that waits for somebody's approval, or None."""
        if self._approvals is None:
            return None
        try:
            if self._approvals.allowed() and self._tells_changes:
                # The client lists the tools again, and its agent sees what was approved.
                changed = {"jsonrpc": JSONRPC_VERSION, "method": TOOLS_LIST_CHANGED}
                self._send_json(self._client_out, self._to_client, changed)
            what = self._approvals.paused(request.name)
        except Exception as exc:  # noqa: BLE001 -- fail open: the call goes on as without it
            self._internal_error("approved tools", exc, id=request.id)
            return None
        if not what:
            return None
        event = "tool_would_pause" if self._shadow else "tool_paused"
        by = {"locked": True} if isinstance(self._approvals, Locked) else {}
        self._log(event, category="D", id=request.id, tool=request.name, changed=what, **by)
        if self._shadow:
            return None
        return self._encode(
            held_back_response(
                request.message,
                self._approvals.message(request.name, what),
                {UNKNOWN_OUTCOME_KEY: "not_sent", "io.stateguard/paused": request.name},
                code=UNKNOWN_OUTCOME_CODE,
                held_as=self._held_as,
            )
        )

    def _check_keys(self, tools: list[Any]) -> None:
        """--keys auto: say, once per tool, whether the server advertises its keys."""
        if not self._expected_keyed:
            return
        listed = {t.get("name"): t for t in tools if isinstance(t, dict)}
        for name in self._expected_keyed:
            if name in self._keys_reported or name not in listed:
                continue
            self._keys_reported.add(name)
            if tool_supports_keys(listed[name]):
                self._log("keys_advertised", tool=name)
            else:
                self._log(
                    "keys_not_advertised",
                    tool=name,
                    reason="the server started under the adapter but lists this tool without "
                    "the keys advertisement; its calls go unkeyed",
                )
        missing = [n for n in self._expected_keyed if n not in listed]
        if missing and not self._keys_missing_reported:
            self._keys_missing_reported = True
            self._log("keyed_tools_not_listed", tools=missing)

    # -- client -> server ----------------------------------------------------

    def pump_client(self) -> None:
        try:
            self._pump_client()
        except OSError as exc:  # the server's stdin is gone: the server exited
            self._log("transport_closed", category="E", direction="client->server", error=str(exc))
        finally:
            self.client_left()
            with self._to_server, contextlib.suppress(OSError):
                self._server_in.close()

    def client_left(self) -> None:
        """The client is gone, or ended the relay: there is nothing more to restart for."""
        with self._link_cond:
            self._client_gone = True
            self._link = LINK_DOWN
            self._link_cond.notify_all()

    def busy(self) -> bool:
        """True while a request of the client's has no answer yet."""
        waiting = (ExecutionState.PENDING, ExecutionState.SENT)
        return any(inv.state in waiting for inv in self.ledger.outstanding())

    def _pump_client(self) -> None:
        for line in self._client_in:
            self._tap(Direction.CLIENT_TO_RELAY, line)
            if self._passthrough:
                self._send_server(line)
                continue
            message = _parse(line)
            identifier = self._track(message)
            self._remember_session(message)
            try:
                self._note_versioned(message)
            except Exception as exc:  # noqa: BLE001 -- fail open; see the module docstring
                self._internal_error("client message", exc)
            if (
                is_request(message, TOOLS_CALL)
                and not isinstance(message.get("params"), dict)
                and self._refuse_malformed_call(line, message, identifier)
            ):
                continue
            if (
                is_request(message, TOOLS_CALL)
                and self._era == "legacy"
                and not self._client_initialized
            ):
                # It never said that it is initialized, and calls a tool: it will not say so later.
                self._client_initialized = True
                if self._link == LINK_UP:  # else after the restarted server's handshake
                    self._handshake_done = True
                    self._discover_tools()
            if is_request(message, TOOLS_CALL) and self._resend_guard is not None:
                self._await_hints(message)
                rekeyed = self._key_resend(message, identifier)
                if rekeyed is not None:
                    message, line = rekeyed, self._encode(rekeyed)
            if is_request(message, TOOLS_CALL) and self._hold_resend(message, identifier):
                continue
            if self._resend_guard is not None and is_notification(
                message, "notifications/cancelled"
            ):
                self._resend_cancelled(message)
            if is_request(message, TOOLS_CALL):
                if self._serialized(message, identifier):
                    self._enqueue_serial(line, message, identifier)
                else:
                    self._on_call(line, message, identifier)
                continue
            try:
                if is_request(message, TOOLS_LIST):
                    self._client_lists.observe_request(message)
            except Exception as exc:  # noqa: BLE001 -- fail open; see the module docstring
                self._internal_error("client message", exc)
            self._send_tracked(identifier, line)
            # Under the initialize protocol, the session is usable once the
            # client's notifications/initialized has reached the server. (The
            # stateless protocol's moment is a server answer: _pump_server.)
            if is_notification(message, "notifications/initialized"):
                self._handshake_done = True
                self._discover_tools()

    def _await_hints(self, message: Any) -> None:
        """
        ``--hold-hinted``: whether a call repeats a write is asked before the call is decided, but
        what a tool does is known from the server's listing. Early in a session, and while a
        server restarts, that is still on its way, and a repeat would slip through.
        """
        params = message.get("params") if isinstance(message, dict) else None
        tool = params.get("name") if isinstance(params, dict) else None
        if not isinstance(tool, str) or self._hints_late:
            return
        declared = self._effects.of(tool).source == "operator"
        if not (self._hold_near if declared else self._hold_hinted):
            return  # the operator's word is enough, except for what its arguments mean
        if self.registry.find(tool) is not None:
            return
        # Once only: the call waits for the listing again before it is decided (_decide).
        self._hints_late = not self._listing_ready.wait(LISTING_WAIT_SECONDS)

    def _hold_resend(self, message: Any, identifier: Any) -> bool:
        """
        ``--hold-resends``: a call identical to a declared ``non_idempotent`` call that may
        already have run (still running, or ended within the window) is answered "not sent"
        here and never reaches the server. Shadow only logs it. True when answered.
        """
        if self._resend_guard is None or identifier is None or not _hashable(identifier):
            return False
        params = message.get("params") if isinstance(message, dict) else None
        if not isinstance(params, dict):
            return False
        invocation = self.ledger.get(identifier)
        try:
            tool = self._does(params, invocation)
            if not self._resend_guard.guards(tool) or self._resend_guard.keyed(tool):
                return False  # keyed, never held (_key_resend)
            held = self._resend_guard.claim(tool, params.get("arguments"), invocation)
        except Exception as exc:  # noqa: BLE001 -- fail open: the call goes on as without it
            self._internal_error("resend guard", exc, id=identifier)
            return False
        if held is None:
            return False
        if held.same_id is not None:
            self._log("resend_same_id", category="D", id=identifier, **held.to_dict())
            return False
        if self._shadow:
            self._log("resend_would_hold", category="D", id=identifier, **held.to_dict())
            return False
        self._log("resend_held", category="D", id=identifier, **held.to_dict())
        first = first_answer(message, held)
        response = (
            self._fitted(identifier, first)
            if first is not None
            else held_response(
                message,
                held,
                code=UNKNOWN_OUTCOME_CODE,
                state_key=UNKNOWN_OUTCOME_KEY,
                held_as=self._held_as,
                look_with=self._look_with(tool),
                until_looked=self._shows(held) is not None,
            )
        )
        with self._answering():
            self.ledger.answered_locally(identifier)
            self._forget(identifier)
            with contextlib.suppress(OSError, ValueError):
                self._send_json(self._client_out, self._to_client, response)
            self._record_invocation(identifier, None, kind="refused")
        return True

    def _key_resend(self, message: Any, identifier: Any) -> dict[str, Any] | None:
        """
        ``--hold-resends`` on a tool with a ``resend_key``: the call to send instead, with the
        provider's key of the earlier identical call it repeats (or a key of its own, minted
        when the client sent none). None: sent as it came. Shadow mode only logs.
        """
        guard = self._resend_guard
        params = message.get("params") if isinstance(message, dict) else None
        if guard is None or identifier is None or not _hashable(identifier):
            return None
        self._rekeyed.pop(identifier, None)  # an earlier call's, if the client reuses its id
        if not isinstance(params, dict) or not guard.keyed(params.get("name")):
            return None
        tool = params["name"]
        try:
            arguments, repeat = guard.claim_keyed(
                tool, params.get("arguments"), self.ledger.get(identifier)
            )
        except Exception as exc:  # noqa: BLE001 -- fail open: the call goes on as without it
            self._internal_error("resend guard", exc, id=identifier)
            return None
        if repeat is not None:
            event = "resend_would_key" if self._shadow else "resend_keyed"
            self._log(event, category="D", id=identifier, **repeat.to_dict())
            if repeat.replaced is not None and not self._shadow:
                self._rekeyed[identifier] = repeat
                while len(self._rekeyed) > 4096:  # calls that never got an answer
                    self._rekeyed.popitem(last=False)
        if self._shadow or arguments == params.get("arguments"):
            return None
        return {**message, "params": {**params, "arguments": arguments}}

    def _resend_cancelled(self, message: dict[str, Any]) -> None:
        """
        ``--hold-resends``: the client cancelled a guarded call it got no answer to. It counts as
        ended now, outcome unknown, so identical calls are held for the window from here on, not
        for as long as the relay runs. The cancellation itself is forwarded as always.
        """
        assert self._resend_guard is not None
        params = message.get("params")
        target = params.get("requestId") if isinstance(params, dict) else None
        if target is None or not _hashable(target):
            return
        try:
            if self._resend_guard.client_cancelled(self.ledger.get(target)):
                self._log("resend_window_started", category="D", id=target, cause="cancelled")
        except Exception as exc:  # noqa: BLE001 -- fail open: a record never breaks a message
            self._internal_error("resend guard", exc, id=target)

    def _refuse_malformed_call(self, line: bytes, message: Any, identifier: Any) -> bool:
        """
        A ``tools/call`` whose ``params`` is not an object fails JSON-RPC validation: answer
        it ``-32602`` here, "not sent" (it never reaches the server), instead of forwarding
        it. Forwarded, a server could stay silent or exit on it, and the client got no answer
        (S7.3 R3, from public report PFI-0001). Shadow only logs it. True when answered.
        """
        if identifier is None or not _hashable(identifier):
            return False
        if self._shadow:
            self._log("malformed_call_would_refuse", category="C", id=identifier)
            return False
        self._log(
            "malformed_call_refused",
            category="C",
            id=identifier,
            reason="tools/call params is not an object",
        )
        response = {
            "jsonrpc": "2.0",
            "id": identifier,
            "error": {
                "code": -32602,
                "message": "Invalid params: a tools/call's params must be an object. "
                "StateGuard did not send it to the MCP server.",
                "data": {UNKNOWN_OUTCOME_KEY: "not_sent"},
            },
        }
        with self._answering():
            self.ledger.answered_locally(identifier)
            self._forget(identifier)
            with contextlib.suppress(OSError, ValueError):
                self._send_json(self._client_out, self._to_client, response)
        return True

    # -- --serialize-tools: one lane, one call at a time -------------------------------

    def _serialized(self, message: Any, identifier: Any) -> bool:
        """Whether this ``tools/call`` goes through the lane (shadow only logs that it would)."""
        if not self._serial_tools or identifier is None or not _hashable(identifier):
            return False
        params = message.get("params") if isinstance(message, dict) else None
        tool = params.get("name") if isinstance(params, dict) else None
        if tool not in self._serial_tools:
            return False
        if self._shadow:
            self._log("serialize_would_apply", id=identifier, tool=tool)
            return False
        return True

    def _enqueue_serial(self, line: bytes, message: Any, identifier: Any) -> None:
        if self._lane_worker is None:
            self._lane_worker = threading.Thread(target=self._serial_worker, daemon=True)
            self._lane_worker.start()
        self._lane_queue.put((line, message, identifier))

    def _lane_busy(self) -> bool:
        """Caller holds ``_lane``."""
        return bool(self._lane_wire or self._lane_clients)

    def _serial_worker(self) -> None:
        """Admit the lane's calls in arrival order, each once the lane is free."""
        while True:
            line, message, identifier = self._lane_queue.get()
            params = message.get("params")
            tool = params.get("name") if isinstance(params, dict) else None
            started = time.monotonic()
            with self._lane:
                waited = self._lane_busy()
                while self._lane_busy() and not self._stopped.is_set():
                    left = self._serial_wait - (time.monotonic() - started)
                    if left <= 0:
                        break
                    self._lane.wait(min(left, 0.5))
                admitted = not self._lane_busy()
                if admitted:
                    self._lane_clients.add(identifier)
            if not admitted:
                self._log(
                    "serialize_timeout",
                    category="E",
                    id=identifier,
                    tool=tool,
                    waited_s=round(time.monotonic() - started, 3),
                    reason="the previous call to a serialised tool is still unresolved",
                )
                self._answer_not_sent(identifier, "serialised tool: the lane did not free")
                continue
            if waited:
                self._log(
                    "serialized",
                    id=identifier,
                    tool=tool,
                    waited_s=round(time.monotonic() - started, 3),
                )
            # Its one answer, whatever it is (relayed, refused, not sent, unknown), frees the
            # client half of the lane (``_send``); what it put on the wire holds the rest.
            try:
                self._on_call(line, message, identifier)
            except Exception as exc:  # noqa: BLE001 -- the lane never stops on one call
                self._internal_error("serialised tools/call", exc, id=identifier)
                with self._lane:
                    self._lane_clients.discard(identifier)
                    self._lane.notify_all()

    def _lane_sent(self, payload: bytes, generation: int) -> None:
        """A request now on the wire: if it calls a serialised tool, the lane holds it."""
        message = _parse(payload)
        if not is_request(message, TOOLS_CALL):
            return
        params = message.get("params")
        if isinstance(params, dict) and params.get("name") in self._serial_tools:
            with self._lane:
                self._lane_wire[message["id"]] = generation

    def _lane_settled(self, identifier: Any) -> None:
        """The server answered *identifier*: a serialised request leaves the wire."""
        with self._lane:
            if self._lane_wire.pop(identifier, None) is not None:
                self._lane.notify_all()

    def _lane_reaped(self, generation: int) -> None:
        """No request to server *generation* or older can still run: they leave the wire."""
        with self._lane:
            for wire in [w for w, g in self._lane_wire.items() if g <= generation]:
                del self._lane_wire[wire]
            self._lane.notify_all()

    def _track(self, message: Any) -> Any:
        """Record a client request in the ledger; its id, or None if not a request."""
        if not isinstance(message, dict) or "method" not in message or "id" not in message:
            return None
        identifier = message["id"]
        if identifier is None:
            return None
        params = message.get("params")
        tool = params.get("name") if isinstance(params, dict) else None
        try:
            invocation = self.ledger.received(
                identifier, str(message["method"]), tool if isinstance(tool, str) else None
            )
            if self._resend_guard is not None and isinstance(params, dict):
                invocation.names = names.things(params.get("arguments"))
        except Exception as exc:  # noqa: BLE001 -- fail open
            self._internal_error("ledger", exc)
            return None
        if _hashable(identifier):
            # An open line, so a request the relay never finishes (it is killed first) is
            # still counted, as ``unfinished`` (``stateguard.adapters.mcp.incidence``).
            try:
                inv = self._inv[identifier] = secrets.token_hex(8)
                self._audit_only(
                    INVOCATION_OPEN_EVENT,
                    inv=inv,
                    id=identifier,
                    method=str(message["method"]),
                    tool=tool if message["method"] == "tools/call" else None,
                )
            except Exception as exc:  # noqa: BLE001 -- fail open: a record never breaks a call
                self._internal_error("invocation record", exc)
        return identifier

    def _send_tracked(self, identifier: Any, line: bytes) -> None:
        """
        Write a client message to the server, recording a request as sent first.

        Never writes to a server known to be gone: it waits (bounded) while a
        restart is in progress, and a request that still cannot go out is
        answered "not sent" -- it was never written, so it certainly did not
        execute. A write that *fails* may have delivered part of the request,
        so that one is UNKNOWN, never "not sent".
        """
        if not self._await_link():
            self._answer_not_sent(identifier, "server unavailable")
            return
        if identifier is not None:
            self.ledger.sent(identifier)
        try:
            self._send_server(line)
        except OSError as exc:
            self._log("send_failed", category="E", id=identifier, error=str(exc))
            if identifier is not None:
                self._resolve_unknown(
                    [self.ledger.send_failed(identifier)],
                    Observed.UNKNOWN_TRANSPORT,
                    connection_available=False,
                )

    @contextlib.contextmanager
    def _answering(self) -> Iterator[None]:
        """Around a local answer, from the ledger's transition to the write: stopping waits."""
        with self._link_cond:
            self._link_waiters += 1
        try:
            yield
        finally:
            with self._link_cond:
                self._link_waiters -= 1
                self._link_cond.notify_all()

    def _answer_not_sent(self, identifier: Any, reason: str) -> None:
        with self._answering():
            self._answer_not_sent_now(identifier, reason)

    def _answer_not_sent_now(self, identifier: Any, reason: str) -> None:
        """
        A request that was never written: it certainly did not execute. Say so --
        but only if the ledger accepted that transition. A request the ledger
        holds as SENT may have executed: it is resolved UNKNOWN and answered so.
        One the ledger already finished has (or is getting) its one answer.
        """
        if identifier is None:
            self._log("notification_dropped", category="E", reason=reason)
            return
        self._forget(identifier)
        if self.ledger.answered_locally(identifier):
            self._log("not_sent", category="E", id=identifier, reason=reason)
            response = not_sent_response(identifier)
        else:
            invocation = self.ledger.get(identifier)
            state = invocation.state if invocation is not None else None
            self._log(
                "not_sent_unconfirmed",
                category="E",
                id=identifier,
                reason=reason,
                ledger_state=state.value if state is not None else None,
            )
            if state is not None and state.finished:
                return  # never two answers for one request
            self.ledger.unknown(identifier, "not_sent_unconfirmed")
            response = self._unknown_answer(identifier, "not_sent_unconfirmed")
        with contextlib.suppress(OSError, ValueError):  # the client may be gone too
            self._send_json(self._client_out, self._to_client, response)

    def _send_decided(self, identifier: Any, payload: bytes, generation: int) -> bool:
        """
        Write a request decided against server *generation*, exactly once.

        The check that the link is up and still that generation, the ledger's
        ``SENT`` and the write happen under ``_to_server``, which the link
        also takes to leave ``up`` (``_on_server_lost``) or to swap servers
        (``_connect``). So a request decided against one server process is
        never written to another. False -- nothing written, nothing recorded
        -- when the server changed: the caller decides again.
        """
        failure: OSError | None = None
        with self._to_server:
            if self.generation != generation or self._link != LINK_UP:
                return False
            if identifier is not None:
                self.ledger.sent(identifier)
            if self._serial_tools:  # before the write: its answer may come at once
                self._lane_sent(payload, generation)
            try:
                self._write_server(payload)
            except OSError as exc:
                failure = exc
        if failure is not None:
            self._log("send_failed", category="E", id=identifier, error=str(failure))
            if identifier is not None:
                self._resolve_unknown(
                    [self.ledger.send_failed(identifier)],
                    Observed.UNKNOWN_TRANSPORT,
                    connection_available=False,
                )
        return True

    def _gate_call(self, identifier: Any) -> int | None:
        """
        The server generation a ``tools/call`` may be decided against: one
        whose link is up and -- after a restart -- whose own tool listing has
        been synced. Waits for a restart in progress (bounded). If no such
        server comes, the call is answered "not sent" and ``None`` returned:
        it is never decided against a dead server's schemas, never forwarded
        unvalidated because a restart was under way.
        """
        reason = "server unavailable"
        waited = self._link != LINK_UP or self._synced_generation != self.generation
        for _ in range(self._max_restarts + 2):
            if not self._await_link():
                break
            generation = self.generation
            if generation == 0:
                return generation  # never restarted: nothing to re-discover
            with self._link_cond:  # the relay answers waiting calls before it stops
                self._link_waiters += 1
            try:
                state = self._await_discovery(generation)
            finally:
                with self._link_cond:
                    self._link_waiters -= 1
                    self._link_cond.notify_all()
            if state == "valid":
                if waited:
                    self._log("call_gated", category="E", id=identifier, generation=generation)
                return generation
            if state == "failed":
                reason = "the restarted server's tools could not be listed"
                break
            # "changed": that server was lost too; wait for the next one.
        if waited:
            self._log("call_gated", category="E", id=identifier, generation=None)
        self._answer_not_sent(identifier, reason)
        return None

    def _await_discovery(self, generation: int, timeout: float | None = None) -> str:
        """
        ``"valid"`` once *generation*'s listing is synced; ``"changed"`` if
        that server is lost first; ``"failed"`` if its listing failed (or did
        not come in ``LISTING_WAIT_SECONDS``) while it stayed up.
        """

        def lost() -> bool:
            return self.generation != generation or self._link != LINK_UP

        def settled() -> bool:
            epoch = self._discovery_epoch
            return (
                self._synced_generation == generation
                or lost()
                or (epoch is not None and epoch in self._failed_epochs)
            )

        first = LISTING_WAIT_SECONDS if timeout is None else min(LISTING_WAIT_SECONDS, timeout)
        with self._listing_done:
            self._listing_done.wait_for(settled, timeout=first)
            if self._synced_generation == generation:
                return "valid"
            if lost():
                return "changed"
            if self._discovery_epoch in self._lost_epochs:
                # The listing could not be written: that server is dying. Its
                # loss (or the timeout) decides, never a decision without it.
                second = RECONNECT_WAIT_SECONDS
                if timeout is not None:
                    second = max(0.0, min(second, timeout - first))
                self._listing_done.wait_for(lost, timeout=second)
                return "changed" if lost() else "failed"
            return "failed"

    def _await_link(self, timeout: float = RECONNECT_WAIT_SECONDS) -> bool:
        """True once the server link is up; False if it is (or stays) down."""
        with self._link_cond:
            self._link_waiters += 1
            try:
                self._link_cond.wait_for(lambda: self._link != LINK_RESTARTING, timeout=timeout)
                return self._link == LINK_UP
            finally:
                self._link_waiters -= 1
                self._link_cond.notify_all()

    def _remember_session(self, message: Any) -> None:
        """What a restarted server needs replayed: the client's initialize."""
        if is_request(message, "initialize"):
            params = message.get("params")
            self._client_init = dict(params) if isinstance(params, dict) else {}
            if self._activity is not None:
                self._activity.client(self._client_init.get("clientInfo"))
            self._client_init_id = message.get("id")
        elif is_notification(message, "notifications/initialized"):
            self._client_initialized = True

    def _surface_unknown(self, *invocations: Any, verdict: Verdict | None = None) -> bool:
        """
        Tell each client its request's outcome is unknown (auto); log it (both).
        With a reconciliation *verdict*, the answer carries it: the outcome is
        still unknown, and attribution unknown, even when the postcondition
        was verified. True if every answer was written to the client's stream
        (written, not known to be read); False if a write failed.
        """
        written = True
        for invocation in invocations:
            if invocation is None:
                continue
            reason = invocation.unknown_reason or "unknown"
            client_id = self._client_of.get(invocation.request_id, invocation.request_id)
            if invocation.request_id != client_id and not self._unanswered(client_id):
                # A retry or re-read whose client already has its one answer
                # (the original's late success came first): nothing to say.
                self._log("unknown_superseded", category="I", id=client_id)
                continue
            self._forget(client_id)
            self._log(
                "outcome_unknown",
                category="I",
                id=client_id,
                method=invocation.method,
                tool=invocation.tool,
                reason=reason,
                surfaced=not self._shadow,
            )
            if self._shadow:
                continue
            try:
                self._send_json(
                    self._client_out,
                    self._to_client,
                    self._unknown_answer(client_id, reason, verdict),
                )
            except OSError:
                written = False
        return written

    def run_deadlines(self) -> None:
        """With ``call_deadline`` set: resolve unanswered requests as unknown. Runs until stop."""
        if self._call_deadline is None:
            return
        tick = min(0.05, self._call_deadline / 4)
        recoverable = self._deadline_scope == "recoverable"
        select = self._first_attempt_resendable if recoverable else None
        while not self._stopped.wait(tick):
            try:
                self._resolve_unknown(
                    self.ledger.expire(self._call_deadline, select=select),
                    Observed.UNKNOWN_DEADLINE,
                )
                if recoverable:
                    self._settle_awaiting()
            except Exception as exc:  # noqa: BLE001 -- never let the deadline thread die
                self._internal_error("deadline", exc)

    def _first_attempt_resendable(self, invocation: Any) -> bool:
        """
        "recoverable" scope: a client's own request the relay could resend. A resend
        is never cut short by the deadline: the deadline is when to try again, and
        the call has been tried again -- except a keyed resend with attempts left
        (D17): its answer may be lost too (R2: a garbage answer, then a truncated
        one), and only its deadline can tell. Tried again, the server answers from
        its record ("in progress" if the call still runs, and the relay waits).
        """
        identifier = getattr(invocation, "request_id", None)
        if isinstance(identifier, str) and identifier.startswith(RETRY_ID_PREFIX):
            return self._keyed_attempts_left(identifier)
        return self._resendable(invocation)

    def _keyed_attempts_left(self, retry_id: str) -> bool:
        """A keyed resend whose call has attempts left (``KEYED_MAX_ATTEMPTS``)."""
        if self._retry_mode != "auto":
            return False
        with self._retry_lock:
            client_id = self._client_of.get(retry_id)
            call = self._calls.get(client_id) if client_id is not None else None
            attempts = self._attempts.get(client_id, 1) if client_id is not None else 0
        return (
            call is not None
            and attempts < KEYED_MAX_ATTEMPTS
            and self._carries_honoured_key(call[0], call[1])
        )

    def _await_answer(self, client_id: Any) -> None:
        """A call past its deadline waits for the first answer of any of its attempts."""
        with self._retry_lock:
            self._awaiting.setdefault(client_id, (time.monotonic(), self.generation))

    def _settle_awaiting(self) -> None:
        """
        Calls past their deadline: done once answered; answered "unknown" once their
        server is replaced or gone for good (no attempt can answer then), or after
        ``answer_timeout``.
        """
        now = time.monotonic()
        with self._retry_lock:
            waiting = list(self._awaiting.items())
        for client_id, (since, generation) in waiting:
            if not self._unanswered(client_id):
                with self._retry_lock:
                    self._awaiting.pop(client_id, None)
                continue
            lost = self.generation != generation or self._link == LINK_DOWN
            if not lost and now - since < self._answer_timeout:
                continue
            with self._retry_lock:
                self._awaiting.pop(client_id, None)
                resends = [r for r, c in self._client_of.items() if c == client_id]
            for retry_id in resends:
                self.ledger.unknown(retry_id, "answer_timeout")
            reason = "server_lost" if lost else "answer_timeout"
            self._forget(client_id)
            self._log("outcome_unknown", category="I", id=client_id, reason=reason, surfaced=True)
            with contextlib.suppress(OSError, ValueError):
                self._send_json(
                    self._client_out,
                    self._to_client,
                    self._unknown_answer(client_id, reason),
                )

    # -- retry ---------------------------------------------------------------

    def _resolve_unknown(
        self,
        invocations: list[Any],
        observed: Observed,
        *,
        connection_available: bool = True,
        probe_channel: bool = False,
        reread_channel: bool = False,
    ) -> None:
        """
        Requests whose outcome is unknown: re-read the ones declared READ_ONLY
        and resend (same key) the ones whose server honours their idempotency
        key, when enabled -- never anything else, see ``decide_retry``;
        reconcile the ones with declared probes; surface the rest.
        *probe_channel*: a restarted server will replace the one these requests
        were written to, and may be probed. *reread_channel*: a restarted
        server will replace it, and a resend may wait for that server.
        """
        waits = (
            observed is Observed.UNKNOWN_DEADLINE
            and self._deadline_scope == "recoverable"
            and not self._shadow
        )
        for invocation in invocations:
            if invocation is None:
                continue
            client_id = self._client_of.get(invocation.request_id, invocation.request_id)
            if self._consider_retry(
                client_id,
                observed,
                connection_available=connection_available,
                reread_channel=reread_channel,
            ):
                if waits:
                    self._await_answer(client_id)
                continue
            if waits and self._unanswered(client_id):
                # Past its deadline but still running: the deadline is when to try
                # again, never a point at which a running call is answered as failed.
                self._log("deadline_waiting", category="I", id=client_id)
                self._await_answer(client_id)
                continue
            begun = self._begin_reconciliation(client_id, invocation, observed, probe_channel)
            if begun is True:
                continue  # answered when the probes are done
            self._surface_unknown(invocation, verdict=begun or None)

    # -- reconciliation (opt-in): verified, or escalated; never resent --------

    def _begin_reconciliation(
        self, client_id: Any, invocation: Any, observed: Observed, probe_channel: bool
    ) -> bool | Verdict:
        """
        True: probes will run on a restarted server and answer the client.
        A ``Verdict``: reconciliation was declared but cannot be done (answer
        with it now). False: not declared for this tool (or shadow mode).
        """
        if self._reconcile is None or invocation.method != TOOLS_CALL or not invocation.tool:
            return False
        spec = self._reconcile.of(invocation.tool)
        if spec is None:
            return False
        if self._shadow:
            self._log(
                "reconcile_skipped",
                category="I",
                id=client_id,
                tool=invocation.tool,
                reason="shadow mode never probes",
            )
            return False
        with self._retry_lock:
            call = self._calls.get(client_id)
        reason: str | None = None
        if observed is not Observed.UNKNOWN_TRANSPORT:
            reason = "the original executor may still be running: no probe can settle the outcome"
        elif not probe_channel:
            reason = (
                "no probe channel: the server is not being restarted (reconciliation needs "
                "--restart N with --restart-policy after-unknown)"
            )
        elif call is None:
            reason = "the call's arguments are not available"
        bound: Any = None
        arguments: Any = None
        if reason is None and call is not None:
            message = json.loads(call[0])
            params = message.get("params") if isinstance(message, dict) else None
            arguments = params.get("arguments") if isinstance(params, dict) else None
            bound = bind_probes(spec, arguments)
            if isinstance(bound, str):
                reason = bound
        if reason is not None or call is None:
            verdict = Verdict(Postcondition.UNDETERMINED, (str(reason),))
            self._record_verdict(client_id, invocation, verdict, probe_generation=None)
            return verdict
        probe_args, keys = bound
        pending = {
            "client_id": client_id,
            "invocation": invocation,
            "spec": spec,
            "arguments": arguments,
            "probe_args": probe_args,
            "keys": keys,
            "origin_generation": call[2],
            "state": "held",
            # One budget for everything this answer waits on (ReconcileSpec.max_seconds).
            "deadline": time.monotonic() + spec.max_seconds,
        }
        with self._reconcile_lock:
            self._pending_reconcile[_id_key(client_id)] = pending
        self.ledger.record_reconciliation(
            invocation.request_id,
            {"event": "pending", "tool": invocation.tool, "probes": len(spec.probes)},
            Postcondition.PENDING,
        )
        self._log(
            "reconcile_pending",
            category="I",
            id=client_id,
            tool=invocation.tool,
            probes=len(spec.probes),
            origin_generation=call[2],
        )
        threading.Thread(target=self._reconcile_worker, args=(pending,), daemon=True).start()
        return True

    def _reconcile_worker(self, pending: dict[str, Any]) -> None:
        try:
            self._run_reconciliation(pending)
        except Exception as exc:  # noqa: BLE001 -- never leave the client without an answer
            self._internal_error("reconciliation", exc, id=pending["client_id"])
            self._finish_reconciliation(
                pending,
                Verdict(Postcondition.UNDETERMINED, ("StateGuard failed while probing",)),
                probe_generation=None,
            )

    def _await_termination(
        self, origin: int, timeout: float = TERMINATION_WAIT_SECONDS
    ) -> TerminationEvidence | None:
        """What the restart that replaced *origin* established; None if none came."""
        with self._link_cond:
            self._link_cond.wait_for(
                lambda: origin in self._termination or self._link == LINK_DOWN,
                timeout=max(0.0, timeout),
            )
            return self._termination.get(origin)

    def _held(self, pending: dict[str, Any]) -> bool:
        """Still waiting for this worker's answer (not taken over by a stopping relay)."""
        with self._reconcile_lock:
            return bool(pending.get("state") == "held")

    def _run_reconciliation(self, pending: dict[str, Any]) -> None:
        """Wait for the restarted server, probe it, decide, answer. Bounded throughout."""
        spec: ReconcileSpec = pending["spec"]
        origin = pending["origin_generation"]
        deadline: float = pending["deadline"]

        def left() -> float:
            return deadline - time.monotonic()

        # No probe unless the restart established that the original executor
        # can no longer act -- a restart alone does not (see TerminationEvidence).
        termination = self._await_termination(origin, min(TERMINATION_WAIT_SECONDS, left()))
        pending["termination"] = termination
        why = termination.applies_to(self._executors.get(origin)) if termination else None
        if termination is None or why is not None:
            reason = (
                f"executor termination not established: {why}; nothing was probed"
                if termination is not None
                else "no probe channel: no restart replaced the server whose outcome is "
                "unknown, so executor termination is not established; nothing was probed"
            )
            verdict = Verdict(Postcondition.UNDETERMINED, (reason,))
            self._finish_reconciliation(pending, verdict, probe_generation=None)
            return
        # One budget for finding a usable restarted server, however many restarts,
        # itself inside the reconciliation's overall budget.
        discovery_ends = min(time.monotonic() + DISCOVERY_BUDGET_SECONDS, deadline)
        generation: int | None = None
        while not self._stopped.is_set():
            remaining = discovery_ends - time.monotonic()
            if remaining <= 0 or not self._await_link(timeout=remaining):
                break
            if self.generation <= origin:
                break  # the link is up, but on the server whose outcome is unknown
            remaining = discovery_ends - time.monotonic()
            if remaining <= 0:
                break
            current = self.generation
            if self._await_discovery(current, timeout=remaining) == "valid":
                generation = current
                break
        if generation is None:
            verdict = Verdict(
                Postcondition.UNDETERMINED,
                ("no probe channel: no restarted server became available",),
            )
            self._finish_reconciliation(pending, verdict, probe_generation=None)
            return
        observations: list[ProbeObservation] = []
        observed_from = _utc_now()
        for index, probe in enumerate(spec.probes):
            if not self._held(pending):
                return  # the relay is stopping and has answered this call itself
            if left() <= 0:
                self._log("reconcile_budget_exhausted", category="I", id=pending["client_id"])
                break  # the budget ran out: decide() reads the missing probes as incomplete
            entry = self.registry.find(probe.tool)
            problem = probe_tool_problem(
                entry is not None, entry.annotations if entry is not None else None
            )
            if problem is not None:
                observation = ProbeObservation(
                    index, probe.tool, ProbeStatus.INVALID, "none", problem
                )
            else:
                response = self._send_probe(
                    probe.tool,
                    pending["probe_args"][index],
                    generation,
                    min(spec.timeout_seconds, max(0.0, left())),
                )
                observation = observe(probe, index, pending["arguments"], response)
            observations.append(observation)
            self._log(
                "reconcile_probe",
                category="I",
                id=pending["client_id"],
                generation=generation,
                **observation.to_dict(),
            )
        observed_to = _utc_now()
        stable = self.generation == generation and self._link == LINK_UP
        verdict = decide(
            spec,
            observations,
            pending["keys"],
            # Only reached when the restart that replaced the origin generation
            # established its executor ended (checked above).
            executor_replaced=termination.established,
            generation_stable=stable,
        )
        verdict = replace(verdict, observed_from=observed_from, observed_to=observed_to)
        self._finish_reconciliation(pending, verdict, probe_generation=generation)

    def _send_probe(
        self, tool: str, arguments: dict[str, str], generation: int, timeout: float
    ) -> dict[str, Any] | None:
        """One read-only probe to *generation* only; its response, or None (no answer)."""
        identifier = next(self._probe_ids)
        while self.ledger.get(identifier) is not None:  # never an id a client has used
            identifier = next(self._probe_ids)
        params: dict[str, Any] = {"name": tool, "arguments": dict(arguments)}
        if self._protocol_meta:
            params["_meta"] = dict(self._protocol_meta)
        waiter: list[Any] = [threading.Event(), None, generation]
        with self._reconcile_lock:
            self._probe_waiters[identifier] = waiter
        try:
            message = {
                "jsonrpc": JSONRPC_VERSION,
                "id": identifier,
                "method": TOOLS_CALL,
                "params": params,
            }
            if not self._send_decided(None, self._encode(message), generation):
                return None  # the server changed first: nothing was written
            waiter[0].wait(timeout=timeout)
            return waiter[1] if isinstance(waiter[1], dict) else None
        finally:
            with self._reconcile_lock:
                self._probe_waiters.pop(identifier, None)
                self._settle_probe(identifier, "answered" if waiter[1] is not None else "expired")

    def _settle_probe(self, identifier: str, state: str) -> None:
        """Remember an issued probe id that is no longer awaited (caller holds the lock)."""
        if identifier not in self._settled_probes:
            self._settled_probes[identifier] = state
            while len(self._settled_probes) > SETTLED_PROBES_KEPT:
                self._settled_probes.popitem(last=False)

    def _take_probe_response(self, identifier: Any, message: dict[str, Any]) -> bool:
        """
        True if *message* answers a probe this relay issued -- matched by exact
        id, never by prefix. The first answer to a probe still awaited on this
        generation is delivered to it; a later, duplicate or other-generation
        answer to an issued probe is dropped (the client never asked for it).
        False for every other response: it takes the normal path to the client.
        """
        if not isinstance(identifier, str):
            return False
        with self._reconcile_lock:
            waiter = self._probe_waiters.get(identifier)
            if waiter is not None and waiter[1] is None and waiter[2] == self.generation:
                waiter[1] = message
                self._settle_probe(identifier, "answered")
                waiter[0].set()
                return True
            if waiter is not None:
                late = "duplicate" if waiter[1] is not None else "other generation"
            elif identifier in self._settled_probes and not self.ledger.in_flight(identifier):
                late = "duplicate" if self._settled_probes[identifier] == "answered" else "late"
            else:
                return False  # not ours, or a client request that happens to share the id
        self._log("reconcile_probe_dropped", category="J", id=identifier, why=late)
        return True

    def _fail_probes(self) -> None:
        """The server went away: probes waiting on it get no answer."""
        with self._reconcile_lock:
            waiters = list(self._probe_waiters.values())
        for waiter in waiters:
            waiter[0].set()

    def _finish_reconciliation(
        self, pending: dict[str, Any], verdict: Verdict, *, probe_generation: int | None
    ) -> bool:
        """
        Record and answer -- exactly once per pending reconciliation. The entry
        stays pending (``answering``) until the answer is written, so a stopping
        relay waits for it instead of losing it. False if another path took it.
        """
        key = _id_key(pending["client_id"])
        with self._reconcile_lock:
            if self._pending_reconcile.get(key) is not pending or pending["state"] != "held":
                return False
            pending["state"] = "answering"
        written = False
        try:
            try:
                self._record_verdict(
                    pending["client_id"],
                    pending["invocation"],
                    verdict,
                    probe_generation=probe_generation,
                    termination=pending.get("termination"),
                )
            except Exception as exc:  # noqa: BLE001 -- the client is still answered
                self._internal_error("reconciliation record", exc, id=pending["client_id"])
            written = self._surface_unknown(pending["invocation"], verdict=verdict)
        finally:
            with self._reconcile_cond:
                self._pending_reconcile.pop(key, None)
                pending["state"] = "answered" if written else "unwritten"
                self._reconcile_cond.notify_all()
            self._log(
                "reconcile_answered",
                category="I",
                id=pending["client_id"],
                postcondition=verdict.postcondition.value,
                # Flushed into the client's stream; whether the client read it is unknown.
                written_to_stream=written,
            )
        return True

    def _settle_reconciliations(self, reason: str) -> None:
        """
        The relay is stopping. Every reconciliation still held is answered now
        (``undetermined``); those whose answer is already being written are
        waited for, at most ``RECONCILE_STOP_WAIT_SECONDS``. Any still unwritten
        then is logged as unconfirmed -- never reported as delivered. Idempotent.
        """
        with self._reconcile_lock:
            held = [p for p in self._pending_reconcile.values() if p["state"] == "held"]
        for item in held:
            self._finish_reconciliation(
                item, Verdict(Postcondition.UNDETERMINED, (reason,)), probe_generation=None
            )
        with self._reconcile_cond:
            self._reconcile_cond.wait_for(
                lambda: not self._pending_reconcile, timeout=RECONCILE_STOP_WAIT_SECONDS
            )
            unconfirmed = list(self._pending_reconcile.values())
        for item in unconfirmed:
            self._log(
                "reconcile_answer_unconfirmed",
                category="E",
                id=item["client_id"],
                tool=item["invocation"].tool,
                state=item["state"],
                reason="the relay stopped before this answer was written",
            )

    def _record_verdict(
        self,
        client_id: Any,
        invocation: Any,
        verdict: Verdict,
        *,
        probe_generation: int | None,
        termination: TerminationEvidence | None = None,
    ) -> None:
        """Append the verdict to the ledger and the audit log. No values: statuses only."""
        entry = {"event": "verdict", "probe_generation": probe_generation, **verdict.to_dict()}
        if termination is not None:
            entry["termination"] = termination.to_dict()
        self.ledger.record_reconciliation(invocation.request_id, entry, verdict.postcondition)
        self._log(
            "reconcile_verdict",
            category="I",
            id=client_id,
            tool=invocation.tool,
            probe_generation=probe_generation,
            resent=False,
            termination=termination.to_dict() if termination is not None else None,
            **verdict.to_dict(),
        )

    def _fallback_to_original(self, client_id: Any, message: Any, observed: Observed) -> bool:
        """
        S4.1: the server rejected a call StateGuard repaired. Send the client's own call
        instead, once -- only where that cannot run anything twice: the server refused the
        arguments themselves (JSON-RPC -32602, saying nothing ran), or the operator declared
        the tool safe to repeat. Otherwise the error is delivered as sent. True if sent.
        """
        if self._shadow or not _hashable(client_id):
            return False
        with self._retry_lock:
            repaired = self._repaired.pop(client_id, None)
            attempts = self._attempts.get(client_id, 1)
        if repaired is None:
            return False
        original, tool, generation = repaired
        error = message.get("error") if isinstance(message, dict) else None
        data = error.get("data") if isinstance(error, dict) else None
        says_what_ran = isinstance(data, dict) and (
            IDEMPOTENCY_OUTCOME in data or EXECUTION_STATE in data
        )
        rejected = (
            isinstance(error, dict) and error.get("code") == INVALID_PARAMS and not says_what_ran
        )
        declaration = self._declaration(tool)
        repeatable = declaration.declared and declaration.effect.repeatable
        if generation != self.generation or not (rejected or repeatable):
            self._log(
                "repair_fallback",
                category="A",
                id=client_id,
                tool=tool,
                observed=observed.value,
                acted=False,
                reason="the server rejected the repaired call and it may have run (not -32602, "
                "not declared safe to repeat): its answer is delivered as sent",
            )
            return False
        payload = self._keyed_payload(original, tool)
        retry_id = next(self._retry_ids)
        while self.ledger.get(retry_id) is not None:  # never an id a client has used
            retry_id = next(self._retry_ids)
        resend = json.loads(payload)
        resend["id"] = retry_id
        self._log(
            "repair_fallback",
            category="A",
            id=client_id,
            tool=tool,
            observed=observed.value,
            acted=True,
            reason="invalid params: the server ran nothing; the client's own call is sent"
            if rejected
            else f"declared {declaration.effect.value}: the client's own call is sent",
        )
        with self._retry_lock:
            self._calls[client_id] = (payload, tool, generation)
            self._client_of[retry_id] = client_id
            self._attempts[client_id] = attempts + 1
        self._repeats(client_id, retry_id, tool)
        if self._send_decided(retry_id, self._encode(resend), generation):
            return True
        self.ledger.answered_locally(retry_id)
        return False

    def _consider_retry(
        self,
        client_id: Any,
        observed: Observed,
        *,
        connection_available: bool = True,
        reread_channel: bool = False,
    ) -> bool:
        """
        Log the retry decision for a tools/call; send the retry if auto says so.
        A re-read after a lost connection cannot go to the dead server: with
        *reread_channel* it waits for the restarted one (``_reread_after_restart``).
        """
        with self._retry_lock:
            call = self._calls.get(client_id)
            attempts = self._attempts.get(client_id, 1)
        if call is None or self._retry_mode == "off":
            return False
        payload, tool, generation = call
        if generation != self.generation:
            return False  # decided against a server that is gone: never re-sent to another
        declaration = self._declaration(tool)
        keyed = self._carries_honoured_key(payload, tool)
        verdict = decide_retry(
            observed,
            declaration,
            attempts_made=attempts,
            connection_available=connection_available and self._link == LINK_UP,
            reread_unknown=self._reread_unknown,
            keyed=keyed,
        )
        acted = verdict.retry and self._retry_mode == "auto"
        deferred = acted and observed is Observed.UNKNOWN_TRANSPORT
        self._log(
            "retry_decision",
            category={Observed.TOOL_ERROR: "F", Observed.AUTH_ERROR: "K"}.get(observed, "I"),
            id=client_id,
            tool=tool,
            observed=observed.value,
            attempts=attempts,
            effect=declaration.to_dict(),
            decision=verdict.decision.value,
            reason=verdict.reason,
            **({"keyed": True} if keyed else {}),
            acted=acted and (not deferred or reread_channel),
            **({"deferred": "until a restarted server is synced"} if deferred else {}),
        )
        if not acted:
            return False
        if observed.outcome_unknown:
            with self._retry_lock:
                self._in_doubt.add(client_id)
        if deferred:
            if not reread_channel:
                self._log(
                    "reread_unsent",
                    category="E",
                    id=client_id,
                    reason="the server was lost and no restart will replace it",
                )
                return False
            # Whichever attempt was lost (a keyed call may be deferred again,
            # D16), the invocation to answer for is the client's own.
            key = _id_key(client_id)
            invocation = self.ledger.get(client_id)
            pending = {"state": "held", "invocation": invocation, "client_id": client_id}
            with self._retry_lock:
                self._pending_rereads[key] = pending
            threading.Thread(
                target=self._reread_worker,
                args=(pending, payload, tool, generation, keyed),
                daemon=True,
            ).start()
            return True
        retry_id = next(self._retry_ids)
        while self.ledger.get(retry_id) is not None:  # never an id a client has used
            retry_id = next(self._retry_ids)
        message = json.loads(payload)
        message["id"] = retry_id
        with self._retry_lock:
            self._client_of[retry_id] = client_id
            self._attempts[client_id] = attempts + 1
        self._repeats(client_id, retry_id, tool)
        # Only to the server it was decided for (send failures resolve as unknown inside).
        if self._send_decided(retry_id, self._encode(message), generation):
            return True
        # The server changed before the retry went out: it was never written.
        self.ledger.answered_locally(retry_id)
        with self._retry_lock:
            self._client_of.pop(retry_id, None)
            self._attempts[client_id] = attempts
        self._log("retry_not_sent", category="E", id=client_id, reason="server changed")
        return False

    def _reread_worker(
        self,
        pending: dict[str, Any],
        payload: bytes,
        tool: str | None,
        origin: int,
        keyed: bool = False,
    ) -> None:
        try:
            self._reread_after_restart(pending, payload, tool, origin, keyed)
        except Exception as exc:  # noqa: BLE001 -- never leave the client without an answer
            self._internal_error("re-read", exc, id=pending["client_id"])
            self._finish_reread(pending, "StateGuard failed while re-reading")

    def _reread_after_restart(
        self,
        pending: dict[str, Any],
        payload: bytes,
        tool: str | None,
        origin: int,
        keyed: bool = False,
    ) -> None:
        """
        A read (or a keyed call) lost with its server: send it once more to the
        restarted server, only once that server's own listing is synced -- and,
        for a keyed call, only if that listing still says the tool honours keys.
        Bounded; if no such server comes, the client is answered "outcome unknown".
        """
        client_id = pending["client_id"]
        discovery_ends = time.monotonic() + DISCOVERY_BUDGET_SECONDS
        generation: int | None = None
        while not self._stopped.is_set():
            remaining = discovery_ends - time.monotonic()
            if remaining <= 0 or not self._await_link(timeout=remaining):
                break
            if self.generation <= origin:
                break  # the link is up, but on the server that lost the read
            remaining = discovery_ends - time.monotonic()
            if remaining <= 0:
                break
            current = self.generation
            if self._await_discovery(current, timeout=remaining) == "valid":
                generation = current
                break
        if generation is None:
            self._finish_reread(pending, "no restarted server became available")
            return
        if keyed and not self._honours_keys(tool):
            self._finish_reread(pending, "the restarted server does not honour idempotency keys")
            return
        with self._retry_lock:
            if pending["state"] != "held":
                return  # the relay is stopping and has answered this call itself
            pending["state"] = "sending"
            attempts = self._attempts.get(client_id, 1)
            retry_id = next(self._retry_ids)
            while self.ledger.get(retry_id) is not None:  # never an id a client has used
                retry_id = next(self._retry_ids)
            self._client_of[retry_id] = client_id
            self._attempts[client_id] = attempts + 1
            self._calls[client_id] = (payload, tool, generation)
        message = json.loads(payload)
        message["id"] = retry_id
        self._repeats(client_id, retry_id, tool)
        self._log("reread_sent", category="I", id=client_id, generation=generation)
        sent = self._send_decided(retry_id, self._encode(message), generation)
        with self._retry_lock:
            self._pending_rereads.pop(_id_key(client_id), None)
            pending["state"] = "sent" if sent else "held"
        if not sent:
            self.ledger.answered_locally(retry_id)
            self._finish_reread(pending, "the restarted server was lost before the re-read")

    def _finish_reread(self, pending: dict[str, Any], reason: str) -> None:
        """Answer a held re-read "outcome unknown" -- exactly once."""
        with self._retry_lock:
            if pending["state"] != "held":
                return
            pending["state"] = "answered"
            self._pending_rereads.pop(_id_key(pending["client_id"]), None)
        self._log("reread_unsent", category="E", id=pending["client_id"], reason=reason)
        self._surface_unknown(pending["invocation"])

    def _settle_rereads(self, reason: str) -> None:
        """The relay is stopping: every re-read still waiting for a server is answered."""
        with self._retry_lock:
            held = [p for p in self._pending_rereads.values() if p["state"] == "held"]
        for pending in held:
            self._finish_reread(pending, reason)

    def _unanswered(self, client_id: Any) -> bool:
        """The client has not had its answer to this tools/call yet."""
        with self._retry_lock:
            return client_id in self._calls

    def _answer_in_doubt(self, client_id: Any, outcome: Outcome) -> None:
        """
        A keyed resend that executed nothing, and leaves the first attempt's
        outcome unknown. In doubt or in progress after a deadline, the original
        may still be running: its late answer still wins for one more deadline.
        """
        original = self.ledger.get(client_id)
        if (
            outcome is Outcome.IN_PROGRESS
            and self._deadline_scope == "recoverable"
            and self._call_deadline is not None
        ):
            # The server says the original is running: its answer is coming. Waited
            # for like any call past its deadline (``_settle_awaiting``).
            self._await_answer(client_id)
            return
        wait = (
            self._call_deadline
            if self._call_deadline is not None
            and outcome in (Outcome.IN_DOUBT, Outcome.IN_PROGRESS)
            and original is not None
            and original.unknown_reason == "deadline"
            else 0.0
        )

        def answer() -> None:
            if wait and self._stopped.wait(wait):
                pass  # stopping: answer now
            if not self._unanswered(client_id):
                return  # the original's late answer came first
            self._forget(client_id)
            with contextlib.suppress(OSError, ValueError):
                self._send_json(
                    self._client_out,
                    self._to_client,
                    self._unknown_answer(client_id, f"idempotency_{outcome.value}"),
                )

        if wait:
            threading.Thread(target=answer, daemon=True).start()
        else:
            answer()

    def _error_after_unknown(self, client_id: Any, observed: Observed) -> bool:
        """
        D15 (R1): a resend, sent because an earlier attempt's outcome was unknown, was answered
        with an internal error (-32603) and is not resent again. That error answers only the
        resend, so it says nothing about the earlier attempt. Passed on, it would tell the client
        a call that ran had failed. The call is answered "outcome unknown" instead (after a
        deadline, once the original has had one more deadline to answer, as
        ``_answer_in_doubt``). A declared read, which no attempt changes anything by, gets its
        error as sent. True: answered here.
        """
        with self._retry_lock:
            in_doubt = client_id in self._in_doubt
            call = self._calls.get(client_id)
        if self._shadow or not in_doubt or observed is not Observed.SERVER_ERROR or call is None:
            return False
        declaration = self._declaration(call[1])
        if declaration.declared and declaration.effect is Effect.READ_ONLY:
            return False
        self._log("internal_error_after_unknown", category="I", id=client_id, action="unknown")
        original = self.ledger.get(client_id)
        wait = (
            self._call_deadline
            if self._call_deadline is not None
            and original is not None
            and original.unknown_reason == "deadline"
            else 0.0
        )

        def answer() -> None:
            if wait and self._stopped.wait(wait):
                pass  # stopping: answer now
            if not self._unanswered(client_id):
                return  # the original's late answer came first
            self._forget(client_id)
            with contextlib.suppress(OSError, ValueError):
                self._send_json(
                    self._client_out,
                    self._to_client,
                    self._unknown_answer(client_id, "in_doubt"),
                )

        if wait:
            threading.Thread(target=answer, daemon=True).start()
        else:
            answer()
        return True

    def _honours_keys(self, tool: str | None) -> bool:
        """The current server's own listing says *tool* honours idempotency keys."""
        entry = self.registry.find(tool) if tool else None
        return entry is not None and tool_supports_keys(entry.definition)

    def _keyed_payload(self, payload: bytes, tool: str | None) -> bytes:
        """
        *payload* with an idempotency key, when keys are on and the tool's
        server honours them -- never for a declared read (it needs none) and
        never in shadow mode. A key the client sent itself is kept.
        """
        if not self._idempotency_keys or self._shadow or self._retry_mode != "auto":
            return payload
        if not self._honours_keys(tool):
            return payload
        declaration = self._declaration(tool)
        if declaration.declared and declaration.effect is Effect.READ_ONLY:
            return payload
        try:
            message = json.loads(payload)
        except ValueError:
            return payload
        if not isinstance(message, dict):
            return payload
        return self._encode(with_key(message, new_key()))

    def _carries_honoured_key(self, payload: bytes, tool: str | None) -> bool:
        if not self._idempotency_keys or not self._honours_keys(tool):
            return False
        try:
            message = json.loads(payload)
        except ValueError:
            return False
        return isinstance(message, dict) and call_key(message) is not None

    def _resendable(self, invocation: Any) -> bool:
        """An unknown outcome the relay can recover: a declared read, or an honoured key."""
        if self._reread_safe(invocation):
            return True
        if invocation is None or self._retry_mode != "auto":
            return False
        client_id = self._client_of.get(invocation.request_id, invocation.request_id)
        with self._retry_lock:
            call = self._calls.get(client_id)
        return call is not None and self._carries_honoured_key(call[0], call[1])

    def _reread_safe(self, invocation: Any) -> bool:
        """An unknown outcome this relay would re-read: a call to a declared READ_ONLY tool."""
        if not self._reread_unknown or self._retry_mode != "auto" or invocation is None:
            return False
        if invocation.method != TOOLS_CALL or not invocation.tool:
            return False
        declaration = self._declaration(invocation.tool)
        return declaration.declared and declaration.effect is Effect.READ_ONLY

    def _does(self, params: dict[str, Any], invocation: Invocation | None) -> Any:
        """
        The tool whose work a call does: the one it names, or, where that is known to run another
        one (``Known.runners``) and the operator declared nothing for it, the one inside.
        """
        tool = params.get("name")
        if self._known is None or not isinstance(tool, str):
            return tool
        if self._effects.of(tool).source == "operator" or self.registry.find(tool) is None:
            return tool
        inside = self._known.runs(tool, params.get("arguments"))
        if invocation is not None:
            invocation.runs = inside
        return inside or tool

    def _inside(self, tool: str) -> str | None:
        """The runner that *tool*, on record but not listed by the server, is reached through."""
        kind = self._known.kinds.get(tool) if self._known is not None else None
        runner = self._known.runner(kind) if self._known is not None and kind is not None else None
        return runner if runner is not None and self.registry.find(runner) is not None else None

    def _hinted_write(self, tool: str) -> bool:
        """``--hold-hinted``: undeclared by the operator, and the server says it is a write."""
        entry = self.registry.find(tool)
        if entry is None and self._known is not None and self._known.kinds.get(tool) == "write":
            return self._inside(tool) is not None and self._effects.of(tool).source != "operator"
        return (
            entry is not None
            and self._effects.of(tool).source != "operator"
            and (hinted_write(self._annotations(entry)) or self._named(entry) == names.NEW)
        )

    def _named(self, entry: RegisteredTool | None) -> str | None:
        """``--hold-named``: what the tool's name says, where nobody else says anything."""
        if entry is None or not self._hold_named or decides(self._annotations(entry)):
            return None
        return names.says(entry.name)

    def _reads(self, entry: RegisteredTool) -> bool:
        """An answer of this tool can show what another call did."""
        marked = (self._annotations(entry) or {}).get("readOnlyHint") is True
        return marked or self._named(entry) == names.READ

    def _annotations(self, entry: RegisteredTool) -> Mapping[str, Any] | None:
        """The server's annotations; with ``--known``, the record's where they decide nothing."""
        own = entry.annotations
        return own if self._known is None else self._known.hints(entry.name, own)

    def _known_key(self, tool: str) -> str | None:
        """``--known``: the argument an undeclared write's provider deduplicates on."""
        entry = self.registry.find(tool) if self._known is not None else None
        if self._known is None or entry is None or not self._hinted_write(tool):
            return None
        return self._known.key(tool, entry.input_schema)

    def _look_with(self, tool: str | None) -> str | None:
        """
        ``--known``: the tool of this server that shows whether *tool* ran, if it lists one or
        reaches it through a runner, which is then named after it: ``getIssue (through read)``.
        """
        reader = self._known.shown_by.get(tool) if self._known is not None and tool else None
        if reader is None or self.registry.find(reader) is not None:
            return reader
        runner = self._inside(reader)
        return None if runner is None else f"{reader} (through {runner})"

    def _shows(self, held: Held) -> frozenset[str] | None:
        """
        The tools whose answer settles whether the undeclared call that *held* one back ran. None:
        nothing does, so it is held for the whole window. For a server not on record, that is any
        tool that reads, and only where a repeat used to go through at once: after an answer that
        left it open, for a call of another session, and for a tool guarded by its name alone.
        """
        is_near = held.differs is not None
        if self._effects.of(held.tool).source == "operator" and not is_near:
            return None
        if held.earlier not in ("unknown", "doubtful", "late") and not held.other_relay:
            return None
        if held.earlier == "running":
            return None
        if self._known is None:
            named = self._named(self.registry.find(held.tool)) is not None
            if held.earlier == "unknown" and not (held.other_relay or named or is_near):
                return None
            can_look = any(self._reads(entry) for entry in self.registry.tools())
            if not can_look:
                return None
            with self._looks_lock:
                return frozenset(reader for reader, _ in self._looks)
        if self._look_with(held.tool) is None:
            return None
        reader = self._known.shown_by[held.tool]
        return None if reader in self._known.lags else frozenset((reader,))

    def _looked(self, held: Held) -> bool:
        """The client has asked, since that call ended, for what shows whether it ran."""
        shows = self._shows(held)
        if shows is None or held.ended_at is None:
            return False
        with self._looks_lock:
            looks = [look for look, asked in self._looks.items() if asked > held.ended_at]
        return any(
            reader in shows and not names.elsewhere(dict(named), held.names)
            for reader, named in looks
        )

    def _look_settles(self, tool: str) -> bool:
        """Whether the client can find out what a call of another session did."""
        return self._shows(Held(tool, None, "unknown", 0.0, 0.0, other_relay=True)) is not None

    def _near_settles(self, tool: str) -> bool:
        """The same for a near repeat of it."""
        unknown = Held(tool, None, "unknown", 0.0, 0.0, other_relay=True, differs=())
        return self._shows(unknown) is not None

    def _near(self, tool: str, arguments: Any) -> tuple[str, dict[str, str]] | None:
        """``--hold-near``: what the call does, as far as the tool's listing tells it."""
        entry = self.registry.find(tool)
        if entry is None:
            return near.same_action(tool, arguments)
        return near.same_action(
            tool,
            arguments,
            schema=entry.input_schema,
            description=entry.description,
        )

    def _promised(self, tool: str, arguments: Any) -> list[str]:
        """The arguments with an id that the tool says it does only once."""
        entry = self.registry.find(tool)
        if entry is None:
            return []
        return near.promised(arguments, schema=entry.input_schema, description=entry.description)

    def _note_look(self, identifier: Any, message: dict[str, Any]) -> None:
        """Remember when a read-only tool was last asked something it answered."""
        invocation = self.ledger.get(identifier)
        entry = self.registry.find(invocation.tool) if invocation and invocation.tool else None
        if invocation is None or entry is None or reports_failure(message):
            return
        reader = entry.name
        if invocation.runs is not None and self._known is not None:
            reader = invocation.runs
            if self._known.kinds.get(reader) != "read":
                return
        elif not self._reads(entry):
            return
        look = (reader, tuple(sorted(invocation.names.items(), key=itemgetter(0))))
        with self._looks_lock:
            self._looks[look] = invocation.received_at
            self._looks.move_to_end(look)
            while len(self._looks) > LOOKS_KEPT:
                self._looks.popitem(last=False)  # forgotten: the agent has to look once more

    def _repeats(self, client_id: Any, retry_id: str, tool: str | None) -> None:
        """The relay sends the call *client_id* once more itself, as *retry_id*: record that."""
        first, again = self.ledger.get(client_id), self.ledger.received(retry_id, TOOLS_CALL, tool)
        if first is not None:  # its answer is a look at the same thing, no more
            again.runs, again.names = first.runs, first.names

    def _unknown_answer(
        self, client_id: Any, reason: str, verdict: Verdict | None = None
    ) -> dict[str, Any]:
        invocation = self.ledger.get(client_id)
        look_with = self._look_with(invocation.does) if invocation is not None else None
        same_id = invocation.same_id if invocation is not None else None
        return unknown_outcome_response(client_id, reason, verdict, look_with, same_id)

    def _declaration(self, tool: str | None) -> EffectDeclaration:
        """The tool's effect declaration (with the server's hints, as the operator chose)."""
        entry = self.registry.find(tool) if tool else None
        return self._effects.of(
            tool or "",
            annotations=self._annotations(entry) if entry is not None else None,
            trust_read_only_hints=self._trust_read_only_hints,
        )

    def _forget(self, client_id: Any) -> None:
        with self._retry_lock:
            self._calls.pop(client_id, None)
            self._repaired.pop(client_id, None)
            self._in_doubt.discard(client_id)
            attempts = self._attempts.pop(client_id, None)
            if attempts is not None and attempts > 1:
                # Kept for the request's invocation record, written once its answer goes out.
                self._spent_attempts[client_id] = attempts
                while len(self._spent_attempts) > 4096:
                    self._spent_attempts.popitem(last=False)

    def _check_result(self, client_id: Any, message: dict[str, Any]) -> None:
        """Log a tools/call result that breaks its tool's contract. Never alters it."""
        if "result" not in message:
            return
        invocation = self.ledger.get(client_id)
        if invocation is None or invocation.method != TOOLS_CALL:
            return
        entry = self.registry.find(invocation.tool) if invocation.tool else None
        check = check_tool_result(
            entry.definition if entry is not None else None, message["result"]
        )
        if not check.ok:
            validity = ResultValidity.INVALID
        elif check.structured_checked:
            validity = ResultValidity.VALID
        else:
            validity = ResultValidity.ENVELOPE_VALID
        self.ledger.record_result_check(client_id, validity)
        if check.issues:
            self._log(
                "result_check",
                category="H" if not check.ok else None,
                id=client_id,
                tool=invocation.tool,
                **check.to_dict(),
            )

    def _deliver_as(self, client_id: Any, message: dict[str, Any]) -> None:
        """Write a retried call's answer to the client, under the client's id."""
        self._forget(client_id)
        self._check_result(client_id, message)
        message = self._noted(client_id, message)
        self._send_json(self._client_out, self._to_client, {**message, "id": client_id})

    def _read_answer(self, identifier: Any, message: dict[str, Any]) -> tuple[bool, bool]:
        """Of the answer to a guarded write: it leaves open whether the service did it; it says
        that the call failed."""
        guard = self._resend_guard
        invocation = self.ledger.get(identifier) if guard is not None else None
        if guard is None or invocation is None or not guard.guards(invocation.does):
            return False, False
        return lost_reply(message), reports_failure(message)

    def _fitted(self, client_id: Any, message: dict[str, Any]) -> dict[str, Any]:
        """``--fix-answers``: *message* in a form that the client does not throw away."""
        if not self._fix_answers or "result" not in message:
            return message
        try:
            invocation = self.ledger.get(client_id)
            if invocation is None or invocation.method != TOOLS_CALL or not invocation.tool:
                return message
            entry = self.registry.find(invocation.tool)
            listed = entry.definition if entry is not None else {}
            if self._approvals is not None and "outputSchema" in listed:
                # What the client holds it against. --shadow lets a tool through that is not locked.
                listed = (self._approvals.shown([listed]) or [listed])[0]
            old = self._negotiated_version is not None and self._negotiated_version < "2025-06-18"
            schema = None if old else listed.get("outputSchema")
            found = fitted(invocation.tool, schema, message["result"])
        except Exception as exc:  # noqa: BLE001 -- fail open: the answer goes on as it came
            self._internal_error("fix answers", exc, id=client_id)
            return message
        if found is None:
            return message
        event = "answer_would_fix" if self._shadow else "answer_fixed"
        about = {"id": client_id, "tool": invocation.tool, "how": found.how, "at": list(found.at)}
        self._log(event, category="H", **about)
        return message if self._shadow else {**message, "result": found.result}

    def _noted(self, client_id: Any, message: dict[str, Any]) -> dict[str, Any]:
        """*message*, an answer for the client, with what the relay knows and the client may not."""
        message = self._fitted(client_id, message)
        repeat = self._rekeyed.pop(client_id, None)
        if repeat is not None:
            message = with_note(message, repeat)
        answered = self.ledger.get(message.get("id"))
        if self._shadow or answered is None or not answered.doubtful or not answered.does:
            return message
        self._log("reply_lost_upstream", category="I", id=client_id, tool=answered.does)
        look_with = self._look_with(answered.does)
        return with_doubt(message, answered.does, look_with, answered.same_id)

    def _internal_error(self, where: str, exc: BaseException, **fields: Any) -> None:
        """Record a StateGuard failure (category Z). The caller fails open."""
        self._log(
            "internal_error",
            category="Z",
            where=where,
            error=f"{type(exc).__name__}: {exc}",
            **fields,
        )

    def _note_versioned(self, message: Any) -> None:
        """
        A client message's protocol ``_meta``. Before the era is known it is
        only a candidate, kept by request id: the client may be probing.
        The server's answer decides (``_on_era_evidence``).
        """
        params = message.get("params") if isinstance(message, dict) else None
        meta = params.get("_meta") if isinstance(params, dict) else None
        if not isinstance(meta, dict) or PROTOCOL_VERSION_META_KEY not in meta:
            return
        versioned = {
            key: value for key, value in meta.items() if key.startswith("io.modelcontextprotocol/")
        }
        if self._activity is not None:
            self._activity.client(meta.get("io.modelcontextprotocol/clientInfo"))
        if self._era == "modern":
            self._protocol_meta = versioned
        elif self._era is None and self._client_init is None and is_request(message, TOOLS_CALL):
            self._era = "modern"
            self._protocol_meta = versioned
            self._discover_tools()
        elif self._era is None and message.get("id") is not None:
            self._versioned[_id_key(message["id"])] = versioned
            while len(self._versioned) > _VERSIONED_LIMIT:
                del self._versioned[next(iter(self._versioned))]

    def _on_era_evidence(self, message: dict[str, Any], identifier: Any) -> None:
        """A server answer to a client request: does it settle the session's era?"""
        if (
            self._client_init_id is not None
            and identifier == self._client_init_id
            and isinstance(message.get("result"), dict)
        ):
            version = message["result"].get("protocolVersion")
            self._negotiated_version = version if isinstance(version, str) else None
            self._name_server(message["result"])
            offers = message["result"].get("capabilities")
            tools = offers.get("tools") if isinstance(offers, dict) else None
            self._tells_changes = isinstance(tools, dict) and tools.get("listChanged") is True
            if self._activity is not None:
                self._activity.named(message["result"])
            # An initialize session: requests carry no per-request version,
            # so neither do the relay's (a probe's _meta is not this session's).
            if self._era == "modern":  # a call came first, and failed: nothing is listed yet
                self._listed = False
                self._listing_ready.clear()
            self._era = "legacy"
            self._protocol_meta = {}
            self._versioned.clear()
            return
        if self._era is not None or identifier is None:
            return
        candidate = self._versioned.pop(_id_key(identifier), None)
        if candidate is not None and isinstance(message.get("result"), dict):
            self._era = "modern"
            self._name_server(message["result"])
            if self._activity is not None:
                self._activity.named(message["result"])
            self._protocol_meta = candidate
            self._versioned.clear()
            self._discover_tools()

    def _on_call(self, line: bytes, message: Any, identifier: Any = None) -> None:
        """
        Decide, then send exactly once.

        ``_decide`` only computes where the call goes and with which bytes;
        this method does the one write. So an exception during the decision
        fails open (the original line goes to the server) and an exception
        during the write cannot cause a second send -- a relay that retried
        a write it could not confirm would risk executing the call twice.
        """
        # Every decision is bound to the server generation it was made
        # against, and is written only to that generation (``_send_decided``).
        # If the server changes in between -- it dies, it is restarted -- the
        # call is gated again and decided again against the new server.
        # Bounded: each round needs a lost server, and restarts are bounded.
        for _ in range(self._max_restarts + 2):
            generation = self._gate_call(identifier)
            if generation is None:
                return  # answered "not sent"
            try:
                to_server, payload = self._decide(line, message, generation)
            except _ServerChangedError:
                self._log("call_regated", category="E", id=identifier, reason="server lost")
                continue
            except Exception as exc:  # noqa: BLE001 -- fail open; see the module docstring
                self._internal_error(
                    "tools/call", exc, id=request_id(message), action="unvalidated"
                )
                to_server, payload = True, line
            if not to_server:
                with self._answering():
                    if identifier is not None:
                        self.ledger.answered_locally(identifier)
                    self._send(self._client_out, self._to_client, payload)
                    self._record_invocation(identifier, None, kind="refused")
                return
            params = message.get("params") if isinstance(message, dict) else None
            tool = params.get("name") if isinstance(params, dict) else None
            if identifier is not None and _hashable(identifier) and payload != line:
                with self._retry_lock:  # forwarded changed: the client's own line is the fallback
                    self._repaired[identifier] = (
                        line,
                        tool if isinstance(tool, str) else None,
                        generation,
                    )
            try:
                payload = self._keyed_payload(payload, tool if isinstance(tool, str) else None)
            except Exception as exc:  # noqa: BLE001 -- fail open: send it without a key
                self._internal_error("idempotency key", exc, id=identifier)
            if identifier is not None and (self._retry_mode != "off" or self._reconcile):
                with self._retry_lock:
                    self._calls[identifier] = (
                        payload,
                        tool if isinstance(tool, str) else None,
                        generation,
                    )
                    self._attempts[identifier] = 1
            if self._send_decided(identifier, payload, generation):
                return
            self._log("call_regated", category="E", id=identifier, reason="server changed")
        self._answer_not_sent(identifier, "the server kept changing")

    @staticmethod
    def _encode(message: Any) -> bytes:
        return json.dumps(message, separators=(",", ":")).encode("utf-8")

    def _decide(self, line: bytes, message: Any, generation: int = 0) -> tuple[bool, bytes]:
        """``(to_server, bytes)`` for one ``tools/call``. Never writes to a stream."""
        try:
            request = ToolCallRequest.parse(message)
        except MalformedMessageError:
            return True, line  # the server's to reject

        stale = not self._listing_ready.wait(LISTING_WAIT_SECONDS) or self._listing_stale
        paused = self._pause(request)
        if paused is not None:
            return False, paused
        evaluated = self._evaluate(line, request)
        if isinstance(evaluated, tuple):
            return evaluated
        outcome, listing = evaluated, "stale" if stale else "current"

        if self._refresh_before_intervening and _intervenes(request, outcome):
            # About to change or block the call: only on a listing that is
            # known to be the server's current one. See the module docstring.
            refreshed = self._refresh_listing()
            if refreshed == "lost" or self.generation != generation or self._link != LINK_UP:
                # The server went away while this call was being decided. Its
                # listing says nothing about the next server: decide again
                # there, never forward on the strength of a dead one.
                raise _ServerChangedError
            if refreshed != "fresh":
                self._log(
                    "call",
                    id=request.id,
                    tool=request.name,
                    action="unvalidated",
                    auto_action=(outcome.auto_action or outcome.action).value,
                    reason="could not confirm the tool listing is current; "
                    "forwarded unchanged rather than act on a possibly stale schema",
                    listing="unconfirmed",
                    would_modify=False,
                    proposal="unvalidated",
                )
                return True, line
            evaluated = self._evaluate(line, request)
            if isinstance(evaluated, tuple):
                return evaluated
            outcome, listing = evaluated, "confirmed"
        elif not self._shadow and _intervenes(request, outcome):
            # S4.1: refresh is off, so nothing confirms this listing is the server's current
            # one. A repair or refusal from a stale listing turns a correct call into a wrong
            # one (A1: false successes on a server that reports errors as text). Withheld:
            # the call goes as the client sent it, and the proposal is logged.
            self._log(
                "call",
                id=request.id,
                tool=request.name,
                action="unvalidated",
                auto_action=(outcome.auto_action or outcome.action).value,
                reason="refresh is off: the listing cannot be confirmed current, so StateGuard "
                "neither repairs nor refuses on it; forwarded unchanged",
                listing="unconfirmed",
                would_modify=False,
                proposal="withheld",
                withheld=_proposal(request, outcome),
            )
            return True, line

        self._log(
            "call",
            id=request.id,
            tool=request.name,
            action=outcome.action.value,
            auto_action=(outcome.auto_action or outcome.action).value,
            reason=outcome.reason,
            listing=listing,
            # What auto mode would do to this call (change or refuse it):
            # in shadow, a proposal -- the call is forwarded as received.
            would_modify=_intervenes(request, outcome),
            # ...and of which kind. "default_fill" is not a repair: the call
            # was valid, and only omitted optionals would be written out.
            proposal=_proposal(request, outcome),
            decisions=[
                {
                    "path": d.path,
                    "decision": d.kind.value,
                    "op": d.operation.op_type.value if d.operation else None,
                    "trust": round(d.operation.trust, 3) if d.operation else None,
                    # For an unresolved decision: "error" is a violation;
                    # "warning" is an undeclared key an open schema allows,
                    # passed through -- observed, not invalid.
                    "severity": d.violation.severity.value if d.violation else None,
                }
                for d in outcome.result.field_decisions()
            ],
        )
        forwarded = forward_message(request, outcome)
        if forwarded is None:
            return False, self._encode(refusal_response(request, outcome))
        if same_json(forwarded, request.message):
            return True, line  # byte-for-byte
        return True, self._encode(forwarded)

    def _evaluate(
        self, line: bytes, request: ToolCallRequest
    ) -> ToolCallOutcome | tuple[bool, bytes]:
        """The outcome against the current registry, or a final ``(to_server, bytes)``."""
        try:
            return self.registry.process_call(request.name, request.arguments)
        except ToolNotFoundError:
            self._log(
                "call",
                id=request.id,
                tool=request.name,
                action="unvalidated",
                reason="no definition for this tool; forwarded for the server to answer",
                would_modify=False,
                proposal="unvalidated",
            )
            return True, line
        except ToolSchemaUnusableError as exc:
            return self._on_unreadable(line, request, exc)
        except ForwardingInvariantError as exc:
            # The gate rejected StateGuard's *own* payload. The client's
            # arguments are not suspect -- forward those, as if no relay.
            self._internal_error("forwarding gate", exc, id=request.id, action="unvalidated")
            return True, line

    def _on_unreadable(
        self, line: bytes, request: ToolCallRequest, exc: ToolSchemaUnusableError
    ) -> tuple[bool, bytes]:
        if self._unreadable == "forward" or self._shadow:
            self._log(
                "call",
                id=request.id,
                tool=request.name,
                action="unvalidated",
                reason=f"schema unreadable; forwarded ({'shadow' if self._shadow else 'policy'}): "
                f"{exc.cause}",
                would_modify=False,
                proposal="unvalidated",
            )
            return True, line
        self._log(
            "call",
            id=request.id,
            tool=request.name,
            action="refuse",
            reason=f"schema unreadable: {exc.cause}",
            would_modify=True,
            proposal="refuse",
        )
        text = (
            f"Not sent: StateGuard cannot read the input schema of {request.name!r}, "
            f"so it cannot check calls to it. {exc.cause}"
        )
        return False, self._encode(tool_error_response(request, text))

    # -- server -> client ----------------------------------------------------

    def pump_server(self) -> None:
        try:
            while True:
                self._pump_server()
                lost = self.generation
                go_on = not self._passthrough and self._on_server_lost()
                # Its process is reaped (a restart stops it first) or no other will be
                # written to: nothing it was sent can still run beside a next call.
                self._lane_reaped(lost)
                if not go_on:
                    break
        except OSError as exc:  # the client's stdout is gone
            self._log("transport_closed", category="E", direction="server->client", error=str(exc))
        finally:
            with self._link_cond:
                self._link = LINK_DOWN
                self._link_cond.notify_all()
            with self._listing_done:  # wake calls gated on a listing too
                self._listing_done.notify_all()
            with self._link_cond:
                # Requests that were waiting for a restart are answered "not
                # sent" before the relay stops -- never left without an answer.
                self._link_cond.wait_for(lambda: self._link_waiters == 0, timeout=2.0)
            self._fail_probes()
            self._settle_reconciliations("no probe channel: the relay is stopping")
            self._settle_rereads("the relay is stopping")
            self._answer_unanswered()
            with self._link_cond:  # an answer the other thread is still writing goes out first
                self._link_cond.wait_for(lambda: self._link_waiters == 0, timeout=2.0)
            self._stopped.set()

    def _answer_unanswered(self) -> None:
        """
        The relay is stopping: every client request it has not answered gets its one answer
        now, never "Connection closed". A request never written is "not sent"; any other
        (written, or waiting between attempts after an UNKNOWN one) is UNKNOWN. The answer to
        one that is COMPLETED or ANSWERED_LOCALLY is already on its way (``_answering``).

        Never in shadow or passthrough mode: the relay does not answer on the server's behalf
        there. Never for a request a reconciliation still holds or is answering: that path owns
        its one answer, and reports it unconfirmed when it cannot finish (CI runs 80-82).
        """
        if self._client_gone or self._shadow or self._passthrough:
            return
        with self._reconcile_cond:
            reconciling = set(self._pending_reconcile)
        for invocation in [*self.ledger.outstanding(), *self.ledger.finished()]:
            identifier = invocation.request_id
            if invocation.recorded or identifier is None:
                continue
            if _hashable(identifier) and _id_key(identifier) in reconciling:
                continue
            if isinstance(identifier, str) and identifier.startswith(RETRY_ID_PREFIX):
                continue  # the relay's own resend: no client is waiting on that id
            if invocation.state in (ExecutionState.COMPLETED, ExecutionState.ANSWERED_LOCALLY):
                continue
            if invocation.state is ExecutionState.PENDING and ExecutionState.SENT not in (
                invocation.history
            ):
                self._answer_not_sent(identifier, "the relay is stopping")
                continue
            if invocation.state is not ExecutionState.UNKNOWN:
                self.ledger.unknown(identifier, "relay_stopping")
            self._log(
                "answered_at_stop", category="E", id=identifier, ledger_state=invocation.state.value
            )
            with contextlib.suppress(OSError, ValueError):  # the client may be gone too
                self._send_json(
                    self._client_out,
                    self._to_client,
                    self._unknown_answer(identifier, "relay_stopping"),
                )

    def _set_link(self, state: str) -> None:
        with self._link_cond:
            self._link = state
            self._up_since = time.monotonic() if state == LINK_UP else None
            self._link_cond.notify_all()
        with self._listing_done:  # calls gated on discovery watch the link too
            self._listing_done.notify_all()

    def _on_server_lost(self) -> bool:
        """
        The server's stdout closed. Settle what was in flight; restart if safe.
        True when a new server is connected and pumping should go on.
        """
        will_try = self._restart is not None and not self._shadow and not self._client_gone
        up_since = self._up_since
        if up_since is not None and time.monotonic() - up_since >= RESTART_RECOVERED_SECONDS:
            self._restarts = 0
        # From here no request is written to the dead process. Taken under
        # _to_server: a call between its link check and its write finishes
        # first (and is then SENT, so settled below), or sees the link down.
        with self._to_server:
            self._set_link(LINK_RESTARTING if will_try else LINK_DOWN)
        # Nothing in flight will be answered: each is UNKNOWN, told so, and
        # never re-sent -- not even to a restarted server. Probes waiting on
        # this server get no answer.
        self._fail_probes()
        unknown = [inv for inv in self.ledger.transport_closed() if inv is not None]
        probe_channel = (
            will_try
            and self._restart_policy == "after-unknown"
            and self._restarts < self._max_restarts
        )
        # Only reads (or keyed calls) in flight: a new server beside them is
        # harmless -- a read changes nothing, a keyed resend is answered from
        # the server's record (Retry).
        only_reads = bool(unknown) and all(self._resendable(inv) for inv in unknown)
        reread_channel = (
            will_try
            and self._restarts < self._max_restarts
            and (self._restart_policy == "after-unknown" or only_reads)
        )
        self._resolve_unknown(
            unknown,
            Observed.UNKNOWN_TRANSPORT,
            connection_available=False,
            probe_channel=probe_channel,
            reread_channel=reread_channel,
        )
        self._abandon_own_listings()
        self._log(
            "server_lost",
            category="E",
            generation=self.generation,
            in_flight_unknown=len(unknown),
            restarts_used=self._restarts,
        )
        if self._activity is not None and not self._client_gone:
            self._activity.note("server_crashed", {})
        if self._restart is None or self._client_gone:
            return False
        if self._shadow:
            self._log("restart_would_attempt", category="E", in_flight_unknown=len(unknown))
            return False
        if unknown and self._restart_policy == "idle-only" and not only_reads:
            self._log(
                "restart_refused",
                category="E",
                in_flight_unknown=len(unknown),
                reason="requests in flight may have executed; a new server beside work the "
                "old one may still be doing is not provably safe (restart policy idle-only)",
            )
            self._set_link(LINK_DOWN)
            return False
        while self._restarts < self._max_restarts:
            self._restarts += 1
            if self._stopped.wait(self._restart_backoff * (self._restarts - 1)):
                break
            try:
                server_in, server_out, termination, executor = _restarted(self._restart())
            except Exception as exc:  # noqa: BLE001 -- a failed restart is counted, not fatal
                self._log("restart_failed", category="E", attempt=self._restarts, error=str(exc))
                continue
            self._record_termination(self.generation, termination)
            self._connect(server_in, server_out, executor)
            with self._to_server:
                # The client may have left while the restart ran (pump_client
                # then closed the *old* stream). Nothing is sent for it: close
                # the new server's stdin so it can exit, and pump it to its end.
                gone = self._client_gone
                if gone:
                    with contextlib.suppress(OSError):
                        self._server_in.close()
            if gone:
                self._set_link(LINK_DOWN)
                self._log("restart_unused", category="E", reason="the client left during it")
            return True
        self._log("restart_exhausted", category="E", restarts_used=self._restarts)
        self._set_link(LINK_DOWN)
        self._settle_rereads("the restart budget is spent: no server to re-read from")
        return False

    def _name_executor(self, generation: int, executor: Any) -> None:
        """Record the embedder's identity for *generation*'s executor; reject bad or reused ones."""
        if executor is None:
            self._executors[generation] = None
            return
        try:
            name = executor_identity(executor)
        except ValueError as exc:
            self._executors[generation] = None
            self._log(
                "executor_identity_rejected", category="E", generation=generation, why=str(exc)
            )
            return
        if name in self._executor_names:
            self._executors[generation] = None
            self._log(
                "executor_identity_rejected",
                category="E",
                generation=generation,
                why="already used by an earlier server generation",
            )
            return
        self._executor_names.add(name)
        self._executors[generation] = name

    def _record_termination(self, generation: int, evidence: TerminationEvidence) -> None:
        """What the restart established about *generation*'s executor; first report wins."""
        if self._reconcile is not None:  # only reconciliation reads it; other logs unchanged
            why = evidence.applies_to(self._executors.get(generation))
            self._log(  # before a call can be decided, and answered, on it
                "executor_termination",
                category="E",
                generation=generation,
                applies=why is None,
                **evidence.to_dict(),
            )
        with self._link_cond:
            self._termination.setdefault(generation, evidence)
            self._link_cond.notify_all()

    def _connect(
        self, server_in: IO[bytes], server_out: IO[bytes], executor: str | None = None
    ) -> None:
        """Swap in a restarted server; re-initialize and re-list before trusting it."""
        with self._to_server:
            old = self._server_in
            self._server_in = server_in
            # With the stream, under the same lock: a call decided against the
            # old generation can never be written to the new stream.
            self.generation += 1
            self._discovery_epoch = None
            self._name_executor(self.generation, executor)
        with contextlib.suppress(OSError):
            old.close()
        self._server_out = server_out
        # The old listing describes a process that no longer exists: forget it,
        # so nothing is validated -- let alone repaired -- against it. Until
        # the new process lists its tools, calls wait for that listing, and if
        # it never comes they are forwarded unvalidated (logged), never checked
        # against the dead process's schemas.
        self._listing_stale = True
        self._listing_ready.clear()  # before the registry: _await_hints looks there first
        self._hints_late = False
        try:
            self.registry.clear()
        except Exception as exc:  # noqa: BLE001 -- fail open
            self._internal_error("registry reset", exc)
        self._listed = False
        self._handshake_done = False  # a new process has had no handshake
        self._log(
            "server_restarted", category="E", generation=self.generation, attempt=self._restarts
        )
        if self._client_init is not None:
            # initialize-era session: replay the handshake before anything else.
            self._reinit_id = f"{REINIT_ID_PREFIX}{self.generation}"
            message = {
                "jsonrpc": JSONRPC_VERSION,
                "id": self._reinit_id,
                "method": "initialize",
                "params": self._client_init,
            }
            try:
                self._send_server(self._encode(message))
            except OSError as exc:
                self._log("reinit_unsent", category="E", error=str(exc))
            return  # the link comes up when the server answers
        # Ask for the tools before the link comes up: calls gated on this
        # generation wait for exactly this listing. Only in a session known
        # to be stateless; with the era still unknown the relay sends nothing
        # of its own, and lists when the server's first answer settles it.
        self._discover_tools()
        self._set_link(LINK_UP)

    def _on_reinit(self, message: dict[str, Any]) -> None:
        """The restarted server answered the replayed initialize."""
        self._reinit_id = None
        result = message.get("result")
        version = result.get("protocolVersion") if isinstance(result, dict) else None
        if version is None or (
            self._negotiated_version is not None and version != self._negotiated_version
        ):
            self._log(
                "reinit_failed",
                category="D",
                expected=self._negotiated_version,
                got=version,
                error=message.get("error"),
            )
            # Not a server this session can use: close it. Its exit is seen as
            # one more lost server, so the attempt counts against the budget.
            with self._to_server, contextlib.suppress(OSError):
                self._server_in.close()
            return
        self._era = "legacy"
        if self._client_initialized:
            try:
                self._send_server(
                    self._encode(
                        {"jsonrpc": JSONRPC_VERSION, "method": "notifications/initialized"}
                    )
                )
            except OSError as exc:
                self._log("reinit_unsent", category="E", error=str(exc))
                return
            self._handshake_done = True
        self._log("reinitialized", category="D", generation=self.generation, version=version)
        # Lists now if the client had completed its handshake; otherwise when
        # its notifications/initialized arrives (_pump_client).
        self._discover_tools()
        self._set_link(LINK_UP)

    def _abandon_own_listings(self) -> None:
        """Listings requested from a dead server will never complete."""
        with self._listing_done:
            epochs = set(self._epoch_of.values())
            for identifier in self._epoch_of:
                self._settle_own(identifier)
            self._epoch_of.clear()
            self._first_page_ids.clear()
            self._lost_epochs |= epochs
        for epoch in epochs:
            self._finish_epoch(epoch, ok=False)
        self._own_lists = ToolListAccumulator()
        self._listing_ready.set()  # calls are not held for a listing that cannot come

    def _pump_server(self) -> None:
        for line in self._server_out:
            self._tap(Direction.SERVER_TO_RELAY, line)
            if self._passthrough:
                self._send(self._client_out, self._to_client, line)
                continue
            message = _parse(line)
            if self._approvals is not None and not self._shadow:
                line, message = self._readable(line, message)
            identifier = request_id(message)
            carried = self._bridge_state(message) if self._bridged else None
            if (
                self._lane_wire
                and carried != "unknown"
                and is_response(message)
                and _hashable(identifier)
            ):
                self._lane_settled(identifier)  # the server answered: it is done with it
            if (
                is_response(message)
                and self._reinit_id is not None
                and identifier == self._reinit_id
            ):
                self._on_reinit(message)
                continue
            if is_response(message) and self._take_probe_response(identifier, message):
                continue  # a probe the relay issued: the client never asked for this one
            # Relay-owned listings are matched by exact issued id, never by prefix:
            # a client is free to use any id, including one that looks like ours.
            own = is_response(message) and _hashable(identifier) and identifier in self._epoch_of
            if own and self.ledger.in_flight(identifier):
                # The client reused an id the relay issued while it was pending:
                # the relay asked first; the next answer with this id is the client's.
                self._log("response_id_collision", category="J", id=identifier)
            if (
                is_response(message)
                and not own
                and _hashable(identifier)
                and identifier in self._settled_own
                and not self.ledger.in_flight(identifier)
            ):
                self._log("own_response_dropped", category="J", id=identifier)
                continue  # a late or duplicate answer to a listing the relay asked for
            if is_response(message) and not own:
                try:
                    self._on_era_evidence(message, identifier)
                except Exception as exc:  # noqa: BLE001 -- fail open
                    self._internal_error("session lifecycle", exc)
            if own:
                try:
                    self._on_own_listing(message)
                except Exception as exc:  # noqa: BLE001 -- fail open
                    self._internal_error("relay tools/list", exc)
                    self._finish_epoch(self._epoch_of.get(identifier, self._chain_epoch), ok=False)
                    self._listing_ready.set()  # never hold calls on a listing that failed
                continue  # the client never asked for this one
            if (
                is_response(message)
                and _hashable(identifier)
                and not is_conformant_response(message)
                and self._recover_nonconformant(identifier)
            ):
                continue  # resent: the client gets the resend's answer
            if carried is not None and self._on_bridge_failure(message, identifier, carried):
                continue
            if is_response(message) and identifier is not None and not self._deliverable(message):
                continue
            try:
                if is_response(message):
                    listing = self._client_lists.observe_response(message)
                    if listing is not None:
                        self._sync(listing, source="client tools/list")
                elif is_notification(message, TOOLS_LIST_CHANGED):
                    self._listing_stale = True
                    self._listing_ready.clear()
                    self._request_listing()
            except Exception as exc:  # noqa: BLE001 -- fail open
                self._internal_error("server message", exc)
                self._listing_ready.set()
            shown = message if self._approvals is None else self._held_to(message)
            if shown is not message:
                self._send_json(self._client_out, self._to_client, shown)
                continue
            if (
                (self._resend_guard is not None or self._fix_answers)
                and is_response(message)
                and _hashable(identifier)
                and (noted := self._noted(identifier, message)) is not message
            ):
                self._send_json(self._client_out, self._to_client, noted)
                continue
            self._send(self._client_out, self._to_client, line, message)  # untouched

    @staticmethod
    def _bridge_state(message: Any) -> str | None:
        """``unknown`` or ``not_sent``, when the bridge reports a request that got no answer."""
        error = message.get("error") if is_response(message) else None
        data = error.get("data") if isinstance(error, dict) else None
        state = data.get(UNKNOWN_OUTCOME_KEY) if isinstance(data, dict) else None
        return state if state in ("unknown", "not_sent") else None

    def _on_bridge_failure(self, message: dict[str, Any], identifier: Any, state: str) -> bool:
        """
        A request to a server reached by URL that got no answer. ``unknown``: as any lost answer
        (a read is resent, a write is not). ``not_sent``: it never ran, so it holds nothing back;
        the client gets the bridge's error, which says why. False: pass it on as it came.
        """
        if self._shadow or not _hashable(identifier) or not self.ledger.in_flight(identifier):
            return False
        client_id = self._client_of.get(identifier, identifier)
        if state == "unknown":
            unknown = self.ledger.unknown(identifier, "connection_lost")
            if unknown is None:
                return False
            if not self._consider_retry(client_id, Observed.UNKNOWN_DEADLINE):
                self._surface_unknown(unknown)
            return True
        if not self.ledger.never_ran(identifier):
            return False
        if client_id != identifier:
            # A resend that never arrived says nothing about the attempt before it.
            self._surface_unknown(self.ledger.get(client_id))
            return True
        self._forget(identifier)
        self._log("not_sent", category="E", id=identifier, reason=message["error"].get("message"))
        self._send_json(self._client_out, self._to_client, message)
        return True

    def _recover_nonconformant(self, identifier: Any) -> bool:
        """
        A server answer that is not a conformant JSON-RPC 2.0 response (category C):
        the client cannot use it, and nothing in it says what happened. A call the
        relay could resend -- a declared read, an honoured key -- is resent, its
        outcome unknown. Any other call is answered "outcome unknown": passed through,
        a client's SDK may turn it into an error, a false failure if the call ran (A2).
        True when handled here. Shadow mode only logs and passes it through: False.
        """
        invocation = self.ledger.get(identifier)
        tracked = invocation is not None and self.ledger.in_flight(identifier)
        recoverable = tracked and not self._shadow and self._resendable(invocation)
        client_id = self._client_of.get(identifier, identifier)
        action = "resent" if recoverable else ("passed_through" if self._shadow else "unknown")
        self._log("nonconformant_answer", category="C", id=client_id, action=action)
        if self._shadow or not tracked:
            return False
        unknown = self.ledger.unknown(identifier, "nonconformant")
        if unknown is None:
            return False
        # The server is up and answered: resent now, as after a deadline (not deferred to a
        # restarted server, as after a lost connection). Not resendable, or no attempt left:
        # the client is told the outcome is unknown.
        if not (recoverable and self._consider_retry(client_id, Observed.UNKNOWN_DEADLINE)):
            self._surface_unknown(unknown)
        return True

    def _note_failure(self, client_id: Any, failure: FailureClassification | None) -> None:
        """Log an auth failure as category K: never retried, the operator's to resolve."""
        if failure is None or not failure.is_auth:
            return
        invocation = self.ledger.get(client_id)
        self._log(
            "auth_failure",
            category="K",
            id=client_id,
            tool=invocation.tool if invocation is not None else None,
            **failure.to_dict(),
        )

    def _deliverable(self, message: dict[str, Any]) -> bool:
        """Whether a server response goes to the client: not if it already has its answer."""
        identifier = message["id"]
        try:
            result = message.get("result")
            is_error = "error" in message or (
                isinstance(result, dict) and result.get("isError") is True
            )
            # What kind of failure (auth, protocol, tool ...): deterministic
            # rules only, see stateguard.adapters.mcp.failures. Decides the
            # retry verdict; never the answer, which is delivered as sent.
            failure = classify_response(message) if is_error else None
            observed = failure.observed if failure is not None else Observed.TOOL_ERROR
            doubtful, failed = self._read_answer(identifier, message)
            if self._resend_guard is not None:  # first: a repeat may come any moment
                self._resend_guard.answered_late(self.ledger.get(identifier), message)
            disposition = self.ledger.response(
                identifier,
                is_error=is_error,
                asked=asks_client(message),
                doubtful=doubtful,
                failed=failed,
            )
            if self._resend_guard is not None and disposition is ResponseDisposition.DELIVER:
                self._note_look(identifier, message)
            if _hashable(identifier) and identifier in self._client_of:
                # Never delivered raw: the client knows its own id, not ours.
                client_id = self._client_of.get(identifier)
                if (
                    disposition is ResponseDisposition.DELIVER
                    and client_id is not None
                    and not self._unanswered(client_id)
                ):
                    # The original's late answer came first: the client has it.
                    self._log("reread_superseded", category="J", id=client_id)
                elif (
                    disposition is ResponseDisposition.DELIVER
                    and client_id is not None
                    and (left_unknown := _resend_left_unknown(message)) is not None
                ):
                    # The server executed nothing for the resend, and that says
                    # nothing about the first attempt: in doubt, in progress, or
                    # a rejection (store down, key mismatch). The client is told
                    # "outcome unknown" (after a deadline, once the original has
                    # had one more deadline to answer). A resend answered
                    # "not executed" or "expired" is delivered as the server sent it.
                    self._log(
                        "idempotency_in_doubt",
                        category="I",
                        id=client_id,
                        outcome=left_unknown.value,
                    )
                    self._answer_in_doubt(client_id, left_unknown)
                elif (
                    disposition is ResponseDisposition.LATE
                    and not is_error
                    and client_id is not None
                    and self._unanswered(client_id)
                ):
                    # D17: a resend past its own deadline (tried again since) answered
                    # first, and the client is still waiting: its answer.
                    self._log(
                        "late_answer_delivered", category="I", id=client_id, attempt=identifier
                    )
                    self._deliver_as(client_id, message)
                elif disposition is ResponseDisposition.DELIVER and client_id is not None:
                    self._note_failure(client_id, failure)
                    if not (is_error and self._consider_retry(client_id, observed)) and not (
                        is_error and self._error_after_unknown(client_id, observed)
                    ):
                        self._deliver_as(client_id, message)
                else:
                    self._log(
                        "response_dropped",
                        category="J",
                        id=identifier,
                        disposition=disposition.value,
                    )
                return False
            if (
                disposition is ResponseDisposition.LATE
                and not is_error
                and _hashable(identifier)
                and self._unanswered(identifier)
                and self._attempts.get(identifier, 1) > 1
            ):
                # Re-read pending, client still waiting: the original's late
                # success is the first answer. The re-read's is then dropped.
                self._log("late_answer_delivered", category="I", id=identifier)
                self._deliver_as(identifier, message)
                return False
            if disposition is ResponseDisposition.DELIVER:
                self._note_failure(identifier, failure)
                if is_error and self._fallback_to_original(identifier, message, observed):
                    return False
                if is_error and self._consider_retry(identifier, observed):
                    return False
                self._forget(identifier)
                self._check_result(identifier, message)
        except Exception as exc:  # noqa: BLE001 -- fail open: deliver
            self._internal_error("ledger", exc)
            return True
        if disposition in (ResponseDisposition.DELIVER, ResponseDisposition.UNSOLICITED):
            return True
        self._log(
            "response_dropped" if not self._shadow else "response_would_drop",
            category="J",
            id=message["id"],
            disposition=disposition.value,
            is_error=is_error,
        )
        return self._shadow  # shadow never changes traffic

    def _settle_own(self, identifier: Any) -> None:
        """Remember a relay-owned id that is no longer awaited (bounded)."""
        if isinstance(identifier, str):
            self._settled_own[identifier] = None
            while len(self._settled_own) > SETTLED_PROBES_KEPT:
                self._settled_own.popitem(last=False)

    def _on_own_listing(self, message: Any) -> None:
        identifier = request_id(message)
        with self._listing_done:
            epoch = self._epoch_of.pop(identifier, 0)
            self._settle_own(identifier)
            if identifier in self._first_page_ids:
                self._first_page_ids.discard(identifier)
                if "result" in message:
                    self._chain_epoch = epoch  # this listing starts accumulating now
        listing = self._own_lists.observe_response(message)
        if listing is not None:
            self._sync(listing, source="relay tools/list")
            self._finish_epoch(self._chain_epoch, ok=True)
            return
        result = message.get("result")
        cursor = result.get("nextCursor") if isinstance(result, dict) else None
        if isinstance(cursor, str) and cursor:
            self._request_listing(cursor, epoch)
        elif "error" in message:
            self._log(
                "tools_list_failed",
                category="K" if classify_response(message).is_auth else None,
                error=message["error"],
                **classify_response(message).to_dict(),
            )
            self._finish_epoch(epoch, ok=False)
            self._listing_ready.set()  # do not hold calls forever


#: Client requests remembered while the session's era is still unknown.
_VERSIONED_LIMIT = 64


def _resend_left_unknown(message: dict[str, Any]) -> Outcome | None:
    """A keyed resend's answer that executed nothing *and* leaves the original unknown."""
    outcome = not_executed_outcome(message)
    if outcome in (
        Outcome.IN_DOUBT,
        Outcome.IN_PROGRESS,
        Outcome.REJECTED_STORE,
        Outcome.REJECTED_MISMATCH,
    ):
        return outcome
    return None


def _id_key(identifier: Any) -> str:
    return json.dumps(identifier, sort_keys=True)


def _hashable(identifier: Any) -> bool:
    return isinstance(identifier, (str, int, float)) and not isinstance(identifier, bool)


def _utc_now() -> str:
    """Wall-clock UTC, millisecond precision: when a probe observation was made."""
    return datetime.now(UTC).isoformat(timespec="milliseconds")


#: JSON-RPC implementation-defined server error: the outcome is unknown.
UNKNOWN_OUTCOME_CODE = -32000
UNKNOWN_OUTCOME_KEY = "io.stateguard/executionState"


POSTCONDITION_KEY = "io.stateguard/postcondition"
#: Which reconciliation contract a verdict in ``data`` follows.
CONTRACT_KEY = "io.stateguard/reconciliationContract"
RECONCILIATION_CONTRACT = "2"
#: The requests that a server answers with what it says of itself.
_GREETINGS = ("initialize", "server/discover")
ATTRIBUTION_KEY = "io.stateguard/attribution"


def _is_tool_error(message: dict[str, Any] | None) -> bool:
    result = message.get("result") if message is not None else None
    return isinstance(result, dict) and result.get("isError") is True


def unknown_outcome_response(
    identifier: Any,
    reason: str,
    verdict: Verdict | None = None,
    look_with: str | None = None,
    same_id: str | None = None,
) -> dict[str, Any]:
    """
    The relay's answer for a request whose outcome it cannot know.

    A JSON-RPC error, not a tool result: no tool produced it, and a client
    must not read it as the tool's verdict. The message says plainly that
    the request may have executed, so nobody retries a non-idempotent call
    on the strength of it.

    With a reconciliation *verdict*, ``data`` also carries what the probes
    observed: ``postcondition`` (``observed_satisfied`` / ``observed_not_satisfied``
    / ``undetermined``), when and what was checked (``observation``), and the
    things no observation establishes, stated explicitly: execution ``unknown``,
    attribution ``unknown``, durability ``not_established``, operation outcome
    ``unknown``. An observed predicate is never reported as success.
    """
    why = {
        "transport_closed": "the MCP server's connection closed before it answered",
        "deadline": "the MCP server did not answer within the relay's deadline",
        "send_failed": "the request could not be fully written to the MCP server",
        "not_sent_unconfirmed": "the relay could not confirm the request was never sent",
        "in_doubt": "an earlier attempt's outcome is unknown, and the last attempt was answered "
        "with an internal error, which does not show that the earlier one did not run",
        "relay_stopping": "the relay stopped (no server left to ask) before it had an answer",
    }.get(reason, "the relay cannot determine the outcome")
    data: dict[str, Any] = {UNKNOWN_OUTCOME_KEY: "unknown", "io.stateguard/reason": reason}
    message = f"Outcome unknown: {why}. The request may or may not have been executed"
    if same_id is not None:
        message += f". {safe_again(same_id)}"
    else:
        message += "; do not retry it unless it is safe to run twice."
    if look_with:
        message += "" if same_id is not None else f" {look_first(look_with)}"
        data["io.stateguard/lookWith"] = look_with.partition(" ")[0]  # not what it goes through
    if verdict is not None:
        data[CONTRACT_KEY] = RECONCILIATION_CONTRACT
        data[POSTCONDITION_KEY] = verdict.postcondition.value
        data[ATTRIBUTION_KEY] = "unknown"
        data["io.stateguard/durability"] = verdict.durability
        data["io.stateguard/operationOutcome"] = verdict.operation_outcome
        # Stated outright for clients that read one flag: never treat this as success.
        data["io.stateguard/treatAsSuccess"] = False
        observation = verdict.observation()
        if observation is not None:
            data["io.stateguard/observation"] = observation
        data["io.stateguard/reconciliation"] = {
            "reasons": list(verdict.reasons),
            "establishes": verdict.establishes(),
            "does_not_establish": verdict.does_not_establish(),
            "probes": [o.to_dict() for o in verdict.observations],
        }
        when = f" at {verdict.observed_to}" if verdict.observed_to else ""
        if verdict.postcondition is Postcondition.OBSERVED_SATISFIED:
            what = (
                "the declared predicate"
                if verdict.content_checked
                else ("the declared presence-only predicate (content was not checked)")
            )
            message = (
                f"Outcome unknown: {why}. Read-only probes observed {what} holding{when}. "
                "That does not show this request executed or caused it, that it still "
                "holds, or that the operation succeeded. Do not resend it."
            )
        elif verdict.postcondition is Postcondition.OBSERVED_NOT_SATISFIED:
            message += (
                f" Read-only probes observed the declared predicate not holding{when}; "
                "that does not show the request did not execute."
            )
        else:
            message += " Reconciliation could not establish whether the declared predicate holds."
    return {
        "jsonrpc": JSONRPC_VERSION,
        "id": identifier,
        "error": {"code": UNKNOWN_OUTCOME_CODE, "message": message, "data": data},
    }


def not_sent_response(identifier: Any) -> dict[str, Any]:
    """The relay's answer for a request it never wrote: it certainly did not execute."""
    return {
        "jsonrpc": JSONRPC_VERSION,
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


def _about_itself(message: Any) -> set[str]:
    """Of what a server says of itself to the agent, the parts that are in *message*."""
    if isinstance(message, list):
        return {part for one in message if isinstance(one, dict) for part in _about_itself(one)}
    result = message.get("result") if isinstance(message, dict) else None
    if not isinstance(result, dict):
        return set()
    return ({"tools"} if isinstance(result.get("tools"), list) else set()) | (
        {"instructions"} if result.get("instructions") else set()
    )


def _parse(line: bytes) -> Any:
    try:
        return json.loads(line)
    except (ValueError, UnicodeDecodeError, RecursionError):
        return None  # not ours to understand: relayed as-is


#: The executor-scope environment baseline. Only PATH, which the server needs to
#: exec itself and its children; it is not a credential. Everything else is opt-in
#: via --env / --env-passthrough. Not every server runs on this alone (see
#: docs/runtime/WEEK4C_ENVIRONMENT_AND_RESOURCE_BOUNDARY.md).
_ENV_BASELINE = ("PATH",)


def _server_environment(args: Any, parser: argparse.ArgumentParser) -> tuple[dict[str, str], str]:
    """Build the scoped server's environment and working directory, or exit with an error.

    Deterministic and explicit: a minimal baseline plus only what the operator
    passes. Conflicts, malformed entries, missing passthroughs and a bad working
    directory are all refused here, before any server starts. No value is logged.
    """
    explicit: dict[str, str] = {}
    source: dict[str, str] = {}
    for item in args.env_set:
        name, sep, value = item.partition("=")
        if not sep or not name:
            parser.error(f"--env {item!r}: expected NAME=VALUE with a non-empty NAME")
        if name in source:
            parser.error(f"--env: {name} given more than once (via {source[name]} and --env)")
        source[name] = "--env"
        explicit[name] = value
    for name in args.env_passthrough:
        if not name:
            parser.error("--env-passthrough: empty variable name")
        if name in source:
            parser.error(
                f"--env-passthrough: {name} also given via {source[name]} (one source per variable)"
            )
        if name not in os.environ:
            parser.error(
                f"--env-passthrough {name}: not set in the relay's environment; set it, pass "
                "--env {name}=VALUE, or drop the passthrough"
            )
        source[name] = "--env-passthrough"
        explicit[name] = os.environ[name]
    server_env: dict[str, str] = {n: os.environ[n] for n in _ENV_BASELINE if n in os.environ}
    server_env.update(explicit)  # an explicit value overrides the baseline
    server_cwd = "/" if args.server_cwd is None else args.server_cwd
    if not os.path.isdir(server_cwd):
        parser.error(f"--server-cwd {server_cwd!r}: not an existing directory")
    return server_env, server_cwd


def _own_hold_record(command: list[str], *, anywhere: bool) -> str | None:
    """``--hold-record auto``: this server's file, or None if nothing is to be kept here."""
    if is_off():
        return None
    try:
        folder = Path.home() / ".stateguard" / "calls"
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    except (OSError, RuntimeError) as exc:
        raise HoldRecordError(f"~/.stateguard/calls: {exc}") from exc
    return str(folder / f"{server_id(command, anywhere=anywhere)}.db")


def _names(text: str) -> list[str]:
    return [name.strip() for name in text.split(",") if name.strip()]


def _inline_keys(pairs: list[str], parser: argparse.ArgumentParser) -> dict[str, str]:
    """``--write-key TOOL=ARGUMENT`` as tool -> argument path."""
    keys = {}
    for pair in pairs:
        tool, _, path = pair.partition("=")
        if not tool.strip() or not path.strip():
            parser.error(f"--write-key needs TOOL=ARGUMENT, got {pair!r}")
        keys[tool.strip()] = path.strip()
    return keys


def _inline_effects(
    writes: str, reads: str, keyed: dict[str, str], parser: argparse.ArgumentParser
) -> list[dict[str, str]]:
    """``--writes``, ``--reads`` and ``--write-key`` as effect entries."""
    changing, reading = {*_names(writes), *keyed}, set(_names(reads))
    if both := sorted(changing & reading):
        parser.error(f"declared both a read and a write: {', '.join(both)}")
    return [
        *({"name": n, "effect": Effect.NON_IDEMPOTENT.value} for n in sorted(changing)),
        *({"name": n, "effect": Effect.READ_ONLY.value} for n in sorted(reading)),
    ]


def main(argv: list[str] | None = None, *, prog: str | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog=prog, description=__doc__.splitlines()[1] if __doc__ else None
    )
    parser.add_argument(
        "--shadow", action="store_true", help="Observe and log; never change a call."
    )
    parser.add_argument("--audit", metavar="FILE", help="Audit log (JSON lines). Default: stderr.")
    parser.add_argument(
        "--unreadable",
        choices=["refuse", "forward"],
        default="forward",
        help="Calls to a tool whose schema StateGuard cannot read (default: forward, unvalidated).",
    )
    parser.add_argument(
        "--no-listing-refresh",
        action="store_true",
        help="Do not re-list tools before repairing or blocking a call. Risky: on a stale "
        "listing the relay can 'repair' a correct call into a wrong one (see the module docs).",
    )
    parser.add_argument(
        "--call-deadline",
        type=float,
        metavar="SECONDS",
        help="Answer 'outcome unknown' to a request unanswered after SECONDS (default: off).",
    )
    parser.add_argument(
        "--effects",
        metavar="FILE",
        help='Operator effect declarations: {"tools": [{"name", "server"?, "effect"}]}.',
    )
    parser.add_argument(
        "--no-audit", action="store_true", help="Keep no audit log (not even on stderr)."
    )
    parser.add_argument(
        "--fix-answers",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="When a tool's answer does not have the form that the tool promises (its output "
        "schema), many clients throw it away and report an error, although the tool ran. Put it in "
        'that form where this changes nothing that it says ("25.00" for a number, the JSON in '
        "its text); else pass it on as text, marked as an error, with a line that says that the "
        "tool did run. --shadow only logs it.",
    )
    parser.add_argument(
        "--pause-changed",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="When the server gives a tool another text, other arguments or other claims about "
        "itself than a person approved, go on showing the approved one, and answer calls to it "
        "'not sent', until somebody has read the change and allowed it with 'stateguard approve'. "
        "A tool that only reads goes on working while the old calls still fit it. The first "
        "definition seen counts as approved. Kept in ~/.stateguard/approved, so not with "
        "STATEGUARD_ACTIVITY=off. --shadow only logs it.",
    )
    parser.add_argument(
        "--locked",
        metavar="NAME",
        help="Hold the server to what stateguard.lock has under this name ('stateguard lock' "
        "writes both). A tool that is not in it is not shown and not called; one that changed is "
        "shown as it is there, and waits. Takes the place of --pause-changed. Without the file or "
        "the name in it, nothing starts.",
    )
    parser.add_argument(
        "--lock-file",
        metavar="FILE",
        help="Where that file is (default: the nearest stateguard.lock from the current folder "
        "upwards, or from the project that Claude Code names).",
    )
    parser.add_argument(
        "--activity",
        action="store_true",
        help="Keep what 'stateguard summary' shows, on this machine only: times, server and tool "
        "names, outcomes. No arguments or results.",
    )
    parser.add_argument(
        "--known",
        action="store_true",
        help="Where the server does not say which of its tools change something, go by what "
        "'stateguard known' has on record for its package. --writes, --reads, --write-key and "
        "--effects win over it.",
    )
    parser.add_argument(
        "--writes",
        metavar="LIST",
        default="",
        help="Comma-separated tools that change something: declared non_idempotent, without an "
        "--effects file (on top of it, if both are given).",
    )
    parser.add_argument(
        "--reads",
        metavar="LIST",
        default="",
        help="Comma-separated tools that change nothing: declared read_only, as --writes.",
    )
    parser.add_argument(
        "--write-key",
        metavar="TOOL=ARGUMENT",
        action="append",
        default=[],
        help="TOOL is a write whose provider deduplicates on ARGUMENT (its idempotency key): with "
        "--hold-resends a repeat is sent on with the first call's key. Repeatable. Only for a "
        "provider that honours the key: one that ignores it runs the action again.",
    )
    parser.add_argument(
        "--retry",
        choices=["off", "shadow", "auto"],
        default="shadow",
        help="Retry tools declared read_only/idempotent (default: shadow, log only).",
    )
    parser.add_argument(
        "--no-reread-unknown",
        action="store_true",
        help="With --retry auto: never re-read a READ_ONLY tool whose outcome is unknown.",
    )
    parser.add_argument(
        "--no-idempotency-keys",
        action="store_true",
        help="With --retry auto: never add idempotency keys, never resend a keyed call.",
    )
    parser.add_argument(
        "--keys",
        choices=["off", "auto"],
        default="off",
        help="auto: start a Python server under StateGuard's injector, or a Node server with "
        "its preload, so the keyed tools honour idempotency keys (detected from the server "
        "command; anything else runs unkeyed and the audit log says why). Default: off.",
    )
    parser.add_argument(
        "--keyed-tools",
        metavar="LIST",
        help="With --keys auto: comma-separated tools to key, besides those declared "
        "non_idempotent or idempotent in --effects.",
    )
    parser.add_argument(
        "--keys-db",
        metavar="FILE",
        help="With --keys auto: the server's key store (SQLite). Default: ~/.stateguard/keys.db.",
    )
    parser.add_argument(
        "--keys-scope",
        metavar="NAME",
        help="With --keys auto: the key scope. Default: one per server command.",
    )
    parser.add_argument(
        "--trust-read-only-hints",
        action="store_true",
        help="Trust the server's readOnlyHint: a tool it annotates read-only counts as "
        "declared READ_ONLY (unless --effects declares it otherwise). Only for a server "
        "you trust: a wrong hint lets a mutating call be re-sent.",
    )
    parser.add_argument(
        "--deadline-scope",
        choices=["all", "recoverable"],
        default="recoverable",
        help="recoverable (default): --call-deadline is when to try again -- only calls the "
        "relay could resend (declared reads, honoured idempotency keys) are resent at it, "
        "and a call still running is never answered as failed; others wait for their "
        "answer. all: the deadline is a hard bound -- every call unanswered by then is "
        "answered 'outcome unknown'.",
    )
    parser.add_argument(
        "--answer-timeout",
        type=float,
        default=300.0,
        metavar="SECONDS",
        help="With --deadline-scope recoverable: the longest a call past its deadline waits "
        "for an answer before 'outcome unknown' (default 300).",
    )
    parser.add_argument(
        "--serialize-tools",
        default="",
        metavar="LIST",
        help="Comma-separated tools whose calls go to the server one at a time (for a server "
        "that loses concurrent writes): each waits until the server has answered the previous "
        "one, or its process is reaped. Default: none.",
    )
    parser.add_argument(
        "--serialize-wait",
        type=float,
        default=30.0,
        metavar="SECONDS",
        help="With --serialize-tools: a call still waiting for the lane after SECONDS is "
        "answered 'not sent' (it never ran). Default 30.",
    )
    parser.add_argument(
        "--hold-resends",
        type=float,
        metavar="SECONDS",
        help="Hold a client's identical re-send of a tool declared non_idempotent in --effects "
        "while the earlier call is running or ended less than SECONDS ago: it is answered 'not "
        "sent' and never reaches the server. An effects entry's 'resend_ignore' lists argument "
        "paths left out of the comparison. Default: off.",
    )
    parser.add_argument(
        "--held-as",
        choices=HELD_AS,
        default=HELD_AS[0],
        help="With --hold-resends: how a held call is answered. protocol-error (default): a "
        "JSON-RPC error, which some clients raise as an exception. tool-error: a tool result "
        "with isError true, which the model reads like any other tool error.",
    )
    parser.add_argument(
        "--hold-hinted",
        action="store_true",
        help="With --hold-resends: also guard tools you declared nothing for when the server "
        "annotates them as writes. For these an identical call is held only while the earlier one "
        "has no answer (running, cancelled, or outcome unknown).",
    )
    parser.add_argument(
        "--hold-named",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="With --hold-hinted: where neither you, the server nor --known says anything about "
        "a tool, go by its name: one that makes something (create_ticket, send_email) is guarded "
        "like one the server annotates as a write.",
    )
    parser.add_argument(
        "--hold-near",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="With --hold-resends: a call also counts as a repeat when it only differs from an "
        "earlier one in fields that belong to the try (a request id, an idempotency key, the time "
        "of sending), in its reason, or in how a value is written. It is held only while nobody "
        "can know what the earlier one did. The answer names the fields that differ.",
    )
    parser.add_argument(
        "--hold-record",
        metavar="FILE",
        help="With --hold-resends: also keep the guarded calls in FILE (SQLite, created if "
        "missing), so a relay that restarts still holds, or keys, a re-send of a call made before "
        "it stopped. Holds a hash of the arguments, never the arguments. One file per MCP server, "
        "on a local disk; 'auto' keeps one for this server in ~/.stateguard/calls, unless "
        "STATEGUARD_ACTIVITY=off. 'shared' is the one that computers share ('stateguard memory "
        "--help'); 'auto' uses it where it is set. Not used with --shadow. Default: memory only.",
    )
    parser.add_argument(
        "--restart",
        type=int,
        default=0,
        metavar="N",
        help="Restart the server process if it exits, at most N times in a row; one that then "
        "runs for a minute starts a new count (default: 0, never).",
    )
    parser.add_argument(
        "--restart-policy",
        choices=["idle-only", "after-unknown"],
        default="idle-only",
        help="idle-only: never restart while a request's outcome is unknown (default).",
    )
    parser.add_argument(
        "--record",
        metavar="FILE",
        help="Write a redacted recording of all traffic (JSON lines) for replay.",
    )
    parser.add_argument(
        "--record-provenance",
        # ``replay`` is what a replay engine writes; the relay never replays.
        choices=[p.value for p in Provenance if p is not Provenance.REPLAY],
        default=Provenance.LOCAL_DEVELOPMENT.value,
        help="Provenance written into the recording (default: local_development). "
        "real_capture requires --record, --shadow and mask redaction.",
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
        help="Reduce every number a user could have typed to its sign and order of magnitude, "
        "whatever the provenance (always on for real_capture; stateguard capture sets it).",
    )
    parser.add_argument(
        "--passthrough",
        action="store_true",
        help="Kill switch: relay bytes only, StateGuard off. The measurement baseline.",
    )
    parser.add_argument(
        "--executor-scope",
        choices=["none", "pid-namespace", "pid-namespace-unprivileged"],
        default="none",
        help="Run each server generation in its own executor scope (default: none). "
        "pid-namespace: Linux, needs CAP_SYS_ADMIN; the server keeps its host user identity. "
        "pid-namespace-unprivileged: EXPERIMENTAL architecture B -- a user+PID namespace needing "
        "NO host CAP_SYS_ADMIN, but it REMAPS the server's user identity to the relay's uid/gid "
        "(files the server writes are owned by that uid, not root) and needs unprivileged user "
        "namespaces enabled plus a seccomp policy permitting unshare. Both are checked before the "
        "server starts and never downgraded; both satisfy reconcile blocks. Neither is a sandbox.",
    )
    parser.add_argument(
        "--env-passthrough",
        metavar="NAME",
        action="append",
        default=[],
        help="Executor-scope only: also pass this variable's current value from the relay's "
        "environment to the server. Repeatable. Fails before start if NAME is unset.",
    )
    parser.add_argument(
        "--env",
        metavar="NAME=VALUE",
        action="append",
        default=[],
        dest="env_set",
        help="Executor-scope only: set this variable in the server's environment. Repeatable. "
        "Conflicts (a NAME set twice, or both set and passed through) are refused before start.",
    )
    parser.add_argument(
        "--server-cwd",
        metavar="DIR",
        help="Executor-scope only: the server's working directory (must exist). "
        "Default in scope mode: '/' (a neutral directory, not the relay's). "
        "Pass the relay's directory explicitly to keep the pre-4C behaviour.",
    )
    parser.add_argument(
        "server", nargs=argparse.REMAINDER, help="-- then the server command, or its URL"
    )
    args = parser.parse_args(argv)
    command = args.server[1:] if args.server[:1] == ["--"] else args.server
    if not command:
        parser.error("give the server command after --")
    locked = None
    if args.locked is not None:
        if args.passthrough:
            parser.error("--locked: a --passthrough relay holds nothing back")
        try:
            locked = find(args.lock_file), args.locked
            entry(*locked)  # before the server starts: without it, nothing does
        except LockError as exc:
            parser.error(f"--locked: {exc}")
    elif args.lock_file is not None:
        parser.error("--lock-file needs --locked")
    known = identify(command) if args.known else None
    asked = command  # as the config has it, before the relay wraps or resolves it
    bridged = len(command) == 1 and bridge.is_url(command[0])
    if bridged:
        if args.executor_scope in ("pid-namespace", "pid-namespace-unprivileged"):
            parser.error("--executor-scope: a server reached by URL runs elsewhere")
        command = bridge.command_for(command)
    # Which executor-scope architecture (if any). ``unprivileged`` is architecture B;
    # both A and B are scoped. The selection is explicit and never downgraded.
    scoped = args.executor_scope in ("pid-namespace", "pid-namespace-unprivileged")
    unprivileged = args.executor_scope == "pid-namespace-unprivileged"
    real_capture = args.record_provenance == Provenance.REAL_CAPTURE.value
    if real_capture:
        # Checked before the server starts: a refused real capture runs nothing.
        if not args.record:
            parser.error("--record-provenance real_capture needs --record FILE")
        if not args.shadow or args.passthrough:
            parser.error(
                "--record-provenance real_capture is shadow-only: add --shadow "
                "(and drop --passthrough)"
            )
        if args.record_redaction != RecordRedaction.MASK.value:
            parser.error("--record-provenance real_capture requires --record-redaction mask")

    mode = RepairMode.SHADOW if args.shadow else RepairMode.AUTO
    effects = EffectPolicy.from_file(args.effects) if args.effects else None
    inline_keys = _inline_keys(args.write_key, parser)
    inline = _inline_effects(args.writes, args.reads, inline_keys, parser)
    if inline:
        effects = (effects or EffectPolicy()).with_entries(inline)
    if args.keys != "auto" and (args.keyed_tools or args.keys_db or args.keys_scope):
        parser.error("--keyed-tools, --keys-db and --keys-scope apply only with --keys auto")
    if args.keys == "auto" and args.no_idempotency_keys:
        parser.error(
            "--keys auto starts the server with keys; --no-idempotency-keys never uses "
            "them: choose one"
        )
    if args.keys == "auto" and args.retry != "auto":
        parser.error(
            "--keys auto needs --retry auto: the relay sends keys only when it may resend a "
            "call, so without it the server would be keyed for nothing"
        )
    reconcile: ReconcilePolicy | None = None
    if args.effects and effects is not None:
        # Checked before the server starts: an unsafe probe configuration runs nothing.
        try:
            reconcile = ReconcilePolicy.from_file(args.effects, effects)
        except ReconcileConfigError as exc:
            parser.error(f"--effects: {exc}")
        if len(reconcile) and not scoped:
            parser.error(
                f"--effects: reconcile blocks ({', '.join(reconcile.tools())}) need "
                "--executor-scope pid-namespace (or pid-namespace-unprivileged). "
                "Reconciliation probes a restarted server "
                "only once every process that could still execute the lost call has "
                "provably ended; without an executor scope this relay can only reap its "
                "direct child -- a detached descendant could still act. Add "
                "--executor-scope pid-namespace (Linux, CAP_SYS_ADMIN) or "
                "pid-namespace-unprivileged, remove the "
                "reconcile blocks, or embed StdioRelay with a restart factory that returns "
                "Restarted(..., TerminationEvidence.scope_ended(scope, executor=...), "
                "executor=...) for a scope it controls. External systems are never covered "
                "(see docs/runtime/RECONCILIATION_CONTRACT_V2.md)."
            )
        if len(reconcile) and (args.shadow or args.passthrough):
            parser.error(
                "--effects: reconcile blocks are never used in shadow or passthrough mode "
                "(they never probe); remove them for this mode"
            )
        if len(reconcile) and (args.restart < 1 or args.restart_policy != "after-unknown"):
            parser.error(
                "--effects: reconcile probes run on a restarted server: add --restart N "
                "--restart-policy after-unknown (or remove the reconcile blocks)"
            )
    if not scoped and (args.env_passthrough or args.env_set or args.server_cwd is not None):
        parser.error(
            "--env, --env-passthrough and --server-cwd apply only with "
            "--executor-scope pid-namespace (or pid-namespace-unprivileged); without a scope the "
            "server inherits the relay's environment and directory, unchanged"
        )
    server_env: dict[str, str] | None = None
    server_cwd: str | None = None
    if scoped:
        # Checked before the server starts; a missing capability is never downgraded.
        # The platform first: where the scope cannot exist, that is the answer, whatever
        # the program (shutil.which follows sys.platform, so the order is observable).
        # The probe matches the selected architecture (A: CAP_SYS_ADMIN PID namespace;
        # B: unprivileged user+PID namespace). The two are never substituted.
        capability = check_pid_namespace_capability(unprivileged=unprivileged)
        if not capability.available:
            hint = (
                "or ensure unprivileged user namespaces are enabled and unshare is permitted by "
                "the seccomp policy"
                if unprivileged
                else "or on Linux with CAP_SYS_ADMIN"
            )
            parser.error(
                f"--executor-scope {args.executor_scope} is not available here: "
                f"{capability.reason}. Nothing was started. Run without --executor-scope "
                f"(and without reconcile blocks), {hint}."
            )
        resolved = shutil.which(command[0])
        if resolved is None:
            parser.error(f"--executor-scope: the server program {command[0]!r} was not found")
        # Resolve to an absolute path now: the server runs in its own working
        # directory (default '/'), so a relative command would not resolve there.
        command = [os.path.abspath(resolved), *command[1:]]
        # The server's environment is built explicitly, not inherited: a minimal
        # baseline (PATH, needed to exec the program and its children) plus only
        # what the operator passes. Conflicts and missing passthroughs fail here.
        server_env, server_cwd = _server_environment(args, parser)
    keys: relay_keys.KeyedLaunch | relay_keys.Unkeyed | None = None
    if args.keys == "auto":
        # Checked before the server starts. A command that cannot be wrapped with
        # certainty runs as given, unkeyed; the reason goes in the audit log.
        wanted = [t.strip() for t in (args.keyed_tools or "").split(",") if t.strip()]
        if effects is not None:
            wanted += effects.tools_declared(Effect.NON_IDEMPOTENT, Effect.IDEMPOTENT)
        keys = relay_keys.plan(
            command,
            wanted,
            db=args.keys_db,
            scope=args.keys_scope,
            environ=server_env if scoped else None,
        )
        if isinstance(keys, relay_keys.KeyedLaunch):
            command, server_env = keys.command, keys.env
        else:
            print(f"stateguard relay: --keys auto: running unkeyed: {keys.reason}", file=sys.stderr)
    if args.no_audit and args.audit:
        parser.error("--no-audit and --audit: choose one")
    log_path = os.devnull if args.no_audit else args.audit
    audit = open(log_path, "a", encoding="utf-8") if log_path else sys.stderr  # noqa: SIM115
    scopes: list[PidNamespaceScope] = []
    processes: list[subprocess.Popen[bytes]] = []
    if scoped:
        try:
            scopes.append(
                PidNamespaceScope(
                    command, env=server_env, cwd=server_cwd, unprivileged=unprivileged
                )
            )
        except ScopeError as exc:
            parser.error(f"--executor-scope {args.executor_scope}: {exc}")
        server_in, server_out = scopes[0].stdin, scopes[0].stdout
    else:
        processes.append(
            subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=server_env)
        )
        assert processes[0].stdin is not None and processes[0].stdout is not None
        server_in, server_out = processes[0].stdin, processes[0].stdout

    def restart_scoped() -> Restarted:
        # End the old generation's scope first, and report exactly what that
        # established; then start the next generation in a new scope, with the
        # same explicit environment and directory policy.
        evidence = scopes[-1].end()
        new = PidNamespaceScope(
            command, env=server_env, cwd=server_cwd, unprivileged=unprivileged
        )  # may raise: counted
        scopes.append(new)
        return Restarted(new.stdin, new.stdout, evidence, new.identity)

    def restart() -> Restarted:
        if scoped:
            return restart_scoped()
        old = processes[-1]
        if old.poll() is None:  # stdout closed but still running: stop it first
            old.terminate()
            try:
                old.wait(timeout=5)
            except subprocess.TimeoutExpired:
                old.kill()
                old.wait()
        # Reaped: the direct child is gone. That is all this entry point can
        # see -- a descendant it started (in its own session, say) is not -- so
        # the evidence is reported as it is, and never establishes termination.
        reaped = TerminationEvidence.direct_child_reaped(old.returncode)
        new = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=server_env
        )
        assert new.stdin is not None and new.stdout is not None
        processes.append(new)
        return Restarted(new.stdin, new.stdout, reaped)

    recorder = None
    if args.record:
        import uuid

        recorder = Recorder(
            open(args.record, "w", encoding="utf-8"),  # noqa: SIM115 -- closed at exit
            provenance=Provenance(args.record_provenance),
            session=uuid.uuid4().hex,
            policy=RedactionPolicy(
                mode=RecordRedaction(args.record_redaction),
                mask_numbers=args.record_mask_numbers,
            ),
            deterministic=False,
            # Redact and write off the call path: a slow disk never stalls traffic.
            background=True,
            # The relay's settings only: the server command may carry secrets.
            config={
                "mode": "passthrough" if args.passthrough else mode.value,
                "retry": args.retry,
                "restart": args.restart,
                "restart_policy": args.restart_policy,
                "call_deadline": args.call_deadline,
                "listing_refresh": not args.no_listing_refresh,
                "unreadable": args.unreadable,
            },
        )
    serialize_tools = tuple(t.strip() for t in args.serialize_tools.split(",") if t.strip())
    resend_guard, no_record = None, None
    if args.hold_resends is None and args.held_as != HELD_AS[0]:
        parser.error("--held-as needs --hold-resends")
    if args.hold_resends is None and args.hold_record is not None:
        parser.error("--hold-record needs --hold-resends")
    if args.hold_resends is None and args.hold_hinted:
        parser.error("--hold-hinted needs --hold-resends")
    if args.hold_named and not args.hold_hinted:
        parser.error("--hold-named needs --hold-hinted")
    if args.hold_near and args.hold_resends is None:
        parser.error("--hold-near needs --hold-resends")
    if args.hold_resends is not None:
        guarded = effects.tools_declared(Effect.NON_IDEMPOTENT) if effects is not None else []
        if args.hold_resends <= 0:
            parser.error("--hold-resends needs a positive number of seconds")
        if not guarded and not args.hold_hinted:
            parser.error("--hold-resends applies to tools declared non_idempotent in --effects")
        ignore = resend_ignore_paths(args.effects) if args.effects else {}
        provider_keys = resend_keys(args.effects) if args.effects else {}
        record = None
        if args.hold_record is not None and mode is not RepairMode.SHADOW:
            # Shadow sends calls as they came: a key it only would have used must not be recorded.
            path = args.hold_record
            shared = path == "auto"  # until it is known that none is set
            try:
                shared = shared and memory.address() is not None
                if shared:
                    path = memory.SHARED
                elif path == "auto":
                    path = _own_hold_record(asked, anywhere=bridged or known is not None)
                if path is not None:
                    record = memory.open_record(path, args.hold_resends, asked)
            except HoldRecordError as exc:
                if args.hold_record != "auto" or shared:
                    parser.error(f"{'the shared memory' if shared else '--hold-record'}: {exc}")
                no_record = exc  # nobody asked for this file, so nobody has to fix it first
        resend_guard = ResendGuard(
            {name: ignore.get(name, ()) for name in guarded},
            args.hold_resends,
            keys={**provider_keys, **inline_keys},
            record=record,
        )
    relay = StdioRelay(
        ContractGuard.with_mcp(config=GuardConfig(mode=mode)),
        sys.stdin.buffer,
        sys.stdout.buffer,
        server_in,
        server_out,
        audit,
        unreadable=args.unreadable,
        passthrough=args.passthrough,
        refresh_before_intervening=not args.no_listing_refresh,
        call_deadline=args.call_deadline,
        effects=effects,
        retry=args.retry,
        reread_unknown=args.retry == "auto" and not args.no_reread_unknown,
        trust_read_only_hints=args.trust_read_only_hints,
        deadline_scope=args.deadline_scope,
        answer_timeout=args.answer_timeout,
        idempotency_keys=args.retry == "auto" and not args.no_idempotency_keys,
        restart=restart,
        max_restarts=args.restart,
        restart_policy=args.restart_policy,
        recorder=recorder,
        reconcile=reconcile,
        executor=scopes[0].identity if scoped else None,
        expected_keyed=keys.keyed_tools if isinstance(keys, relay_keys.KeyedLaunch) else (),
        serialize_tools=serialize_tools,
        serialize_wait=args.serialize_wait,
        resend_guard=resend_guard,
        held_as=args.held_as,
        hold_hinted=args.hold_hinted,
        hold_named=args.hold_named,
        hold_near=args.hold_near,
        bridged=bridged,
        activity=Activity(asked) if args.activity else None,
        known=known,
        pause_changed=asked if args.pause_changed and not is_off() else None,
        locked=locked,
        fix_answers=args.fix_answers,
    )
    scope_info = (
        {
            # The exact architecture selected, so the audit log is unambiguous.
            "executor_scope": args.executor_scope,
            # Names only, never values: the audit log must never carry a secret.
            "server_env_names": sorted(server_env or {}),
            "server_cwd": server_cwd,
        }
        if scoped
        else {}
    )
    if no_record is not None:
        relay._log("hold_record_failed", category="D", error=repr(no_record))
    relay._log(
        "relay_started",
        mode="passthrough" if args.passthrough else mode.value,
        **({"serialize_tools": list(serialize_tools)} if serialize_tools else {}),
        **({"known": [known.names[0], known.version]} if known is not None else {}),
        **({"pause_changed": True} if args.pause_changed and not is_off() else {}),
        **({"locked": args.locked} if locked is not None else {}),
        **({"fix_answers": True} if args.fix_answers else {}),
        **(
            {
                "hold_resends": {
                    "tools": resend_guard.tools,
                    "window_s": resend_guard.window,
                    "held_as": args.held_as,
                    **({"hinted": True} if args.hold_hinted else {}),
                    **({"named": True} if args.hold_named else {}),
                    **({"near": True} if args.hold_near else {}),
                    **({"record": True} if resend_guard.record is not None else {}),
                }
            }
            if resend_guard is not None
            else {}
        ),
        # The audit log is not redacted. A real capture's server command may
        # carry credentials (``--token ...``): name the program only.
        **(
            {"server_program": os.path.basename(command[0]), "server_args": len(command) - 1}
            if real_capture
            else {"server": command}
        ),
        reconcile_tools=reconcile.tools() if reconcile is not None else [],
        **scope_info,
        **({"keys": keys.describe()} if keys is not None else {}),
    )

    usage.relay_started("stdio")
    started_at = time.monotonic()
    ending = None
    if not scoped:  # a scope ends with the relay, however the relay ends
        ending = Ending(
            lambda: processes[-1], left=relay.client_left, busy=relay.busy, log=relay._log
        )

    def from_client() -> None:
        relay.pump_client()
        # A passthrough relay does not know what is still running.
        if ending is not None and not args.passthrough:
            ending.client_closed()

    with ending.signals() if ending is not None else contextlib.nullcontext():
        threading.Thread(target=from_client, daemon=True).start()
        threading.Thread(target=relay.run_deadlines, daemon=True).start()
        relay.pump_server()  # until the server closes its stdout for good
        if scoped:
            for scope in scopes:  # bounded each; nothing in any scope outlives the relay
                scope.end()
            code = scopes[-1].returncode or 0
        else:
            code = processes[-1].wait()
            if code < 0:  # ended by a signal: as a shell reports it
                code = 128 - code
    if recorder is not None:
        recorder.close()
    usage.relay_stopped("stdio", time.monotonic() - started_at, relay.tally)
    return code


def run(
    argv: list[str] | None = None,
    *,
    prog: str | None = None,
    after: Callable[[int], int] | None = None,
) -> NoReturn:
    """Run the relay as a process entry point and exit with its code.

    *after*, if given, runs once the relay has stopped, with its exit code, and returns the
    code to exit with (``stateguard capture`` writes its bundle there). It must not write to
    stdout: that is the client's stream.

    The client-side pump is a daemon thread that may still be blocked reading
    stdin. Interpreter shutdown with a thread holding stdin's lock aborts the
    process (SIGABRT), so flush what was written and exit directly.
    """
    code = main(argv, prog=prog)
    if after is not None:
        try:
            code = after(code)
        except Exception as exc:  # noqa: BLE001 -- report it; the relay's own run is over
            print(f"stateguard: after the relay stopped: {exc}", file=sys.stderr)
            code = code or 1
    with contextlib.suppress(Exception):
        sys.stdout.flush()
        sys.stderr.flush()
    os._exit(code)


if __name__ == "__main__":
    run()
