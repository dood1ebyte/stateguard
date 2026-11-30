"""
TEST-ONLY: an HTTP/1.1 proxy that injects one labelled fault into the first
MCP ``tools/call`` of a chosen tool, between a client (or StateGuard's HTTP
relay) and a Streamable HTTP MCP server. Never for production traffic.

    python benchmarks/runtime/http_fault_proxy.py --listen 127.0.0.1:9400 \\
        --upstream 127.0.0.1:9301 --mode lost_response --tool add_note \\
        --fault-file /tmp/fault.fired --log /tmp/proxy.log

Modes (the fault fires once per ``--fault-file``; every other request passes):

``none``             pass everything
``kill_before``      close the connection without forwarding (never executed)
``http_503_before``  answer 503 without forwarding (never executed)
``hang_before``      hold the connection, never forward, never answer
``lost_response``    forward, read the whole answer, close without sending it
``http_502_after``   forward, read the whole answer, answer 502 instead
``hang_after``       forward, read the whole answer, then never answer
``cut_stream``       forward; relay the event stream up to (not including)
                     the event carrying the answer, then close mid-stream
                     (a JSON answer is lost whole, as ``lost_response``)
``rpc_internal_error`` answer a JSON-RPC -32603 itself, without forwarding
                     (never executed); ``rpc_internal_error_sse`` the same as an event stream
``rpc_nonconformant`` answer a result that says "jsonrpc": "1.0" itself, without
                     forwarding (never executed; protocol category C)
``session_404``      answer 404 "Session not found" itself, without forwarding: a lost
                     session (never executed)

Adversarial modes (the taxonomy's J, H, C and B): the call is forwarded and runs; the
server's answer is then altered (the body re-sent whole, with a Content-Length):

``dup_answer``           the answer event sent twice (an event stream; J)
``garbage_answer``       the answer replaced by text that is not JSON (H)
``truncated_answer``     the answer cut off half-way (H)
``nonconformant_answer`` the answer says "jsonrpc": "1.0" (C)
``stale_listing``        the first tools/list answer (the client's: the HTTP relay does not
                         list on its own) shows --tool with its first input property
                         capitalised, a schema the server has since changed (B); later
                         listings, the relay's refresh included, are true

Repeated faults (``--mode repeat --every K --cycle MODE,MODE,...``): every K-th ``tools/call``
of --tool that reaches the proxy, from any session (a relay's resends included), gets the next
mode of the cycle (``none`` in the cycle: that one passes); the others pass. Each fault
appends a line to --fault-file:
``<mode> <the call's arguments as JSON>``. For concurrency under repeated faults (R1).

Random faults (``--mode random --q Q --seed S --classes C,C,... [--directive-dir D]
[--server-pidfile P]``; Phase 2 S6): every ``tools/call`` POST (any tool, a relay's resends
included) is one attempt. Attempt n draws from ``random.Random(f"{S}:{n}")``: a fault with
probability Q, its class uniform over C, which may also hold:

``session_loss``  answer 404 with a JSON-RPC "Session not found" error, without forwarding:
                  what a client sees after the server lost its session (never executed)
``after_begin``, ``after_effect``, ``after_record``  the crash points. On an attempt carrying an
                  idempotency key they are the server's own (``STATEGUARD_FAULT=directed``: the
                  point is written to ``D/<fault_directive_name(key)>`` and the call forwarded).
                  On one without a key: after_begin kills the server (SIGKILL, the pid in P)
                  before forwarding; the others forward, read the whole answer, then kill it and
                  drop the answer. A supervisor restarts the server.

Each attempt appends a JSON line to --fault-file: ``{"n", "tool", "drawn", "applied",
"arguments"}``.

Each request runs on its own connection (``Connection: close`` both ways), so
a fault ends exactly one exchange. The server's answer is read by its own
framing (``Content-Length`` or chunks) and passed on with its ``Connection``
header replaced by ``close``: a server that answers ``keep-alive`` whatever the
request asked (Express's event streams do) must not lead the client to send a
second request down a connection this proxy will never read again. ``--log``
gets one line per request:
``<method> <tool or -> <fault or pass>``; ``call <tool>`` lines count what
reached the server.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import re
import signal
import sys
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from stateguard.adapters.mcp.idempotency import IDEMPOTENCY_KEY as KEY_META
from stateguard.adapters.mcp.inject import fault_directive_name

MODES = (
    "none",
    "kill_before",
    "http_503_before",
    "hang_before",
    "lost_response",
    "http_502_after",
    "hang_after",
    "cut_stream",
    "rpc_internal_error",
    "rpc_internal_error_sse",
    "rpc_nonconformant",
    "dup_answer",
    "garbage_answer",
    "truncated_answer",
    "nonconformant_answer",
    "session_404",
    "stale_listing",
    "repeat",
    "random",
)
#: The server-side crash points (random mode): directed for keyed attempts.
CRASH_POINTS = ("after_begin", "after_effect", "after_record")
#: What random mode may draw: the cyclable modes, session_loss and the crash points.
RANDOM_CLASSES = (*(m for m in MODES if m not in ("none", "stale_listing", "repeat", "random",
                                                   "session_404")),
                  "session_loss", *CRASH_POINTS)
#: Modes a repeat cycle may use: one request each, not a listing.
CYCLABLE = tuple(m for m in MODES if m not in ("stale_listing", "repeat", "random"))  # "none": passes
#: Modes that alter the server's answer to the faulted call (it runs first).
ALTERED = ("dup_answer", "garbage_answer", "truncated_answer", "nonconformant_answer")


class Proxy:
    def __init__(self, args: argparse.Namespace) -> None:
        host, _, port = args.upstream.rpartition(":")
        self.upstream = (host, int(port))
        self.mode: str = args.mode
        self.tool: str = args.tool
        self.fault_file = Path(args.fault_file) if args.fault_file else None
        self.log_file = Path(args.log) if args.log else None
        self.listings = 0  # tools/list requests seen (stale_listing)
        self.every: int = getattr(args, "every", 0) or 0
        self.cycle: list[str] = [m for m in (getattr(args, "cycle", "") or "").split(",") if m]
        self.calls = 0  # tools/call requests of --tool seen (repeat)
        self.q: float = getattr(args, "q", 0.0) or 0.0
        self.seed: str = str(getattr(args, "seed", "0"))
        self.classes: list[str] = [c for c in (getattr(args, "classes", "") or "").split(",") if c]
        directive = getattr(args, "directive_dir", None)
        self.directive_dir = Path(directive) if directive else None
        pidfile = getattr(args, "server_pidfile", None)
        self.pidfile = Path(pidfile) if pidfile else None

    def kill_server(self) -> None:
        """Random mode, a crash point on an unkeyed attempt: SIGKILL the server."""
        try:
            os.kill(int(self.pidfile.read_text().strip()), signal.SIGKILL)  # type: ignore[union-attr]
        except (OSError, ValueError, AttributeError):
            pass

    def draw(self, message: Any) -> str | None:
        """Random mode: this attempt's independent draw, and what the proxy does with it."""
        if not (isinstance(message, dict) and message.get("method") == "tools/call"):
            return None
        params = message.get("params") if isinstance(message.get("params"), dict) else {}
        self.calls += 1
        n = self.calls
        rng = random.Random(f"{self.seed}:{n}")
        drawn = rng.choice(self.classes) if rng.random() < self.q else None
        meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
        key = meta.get(KEY_META)
        directive = (
            self.directive_dir / fault_directive_name(key)
            if self.directive_dir is not None and isinstance(key, str)
            else None
        )
        if directive is not None:
            directive.unlink(missing_ok=True)  # an earlier attempt's, never reached
        applied, noted = drawn, drawn
        if drawn == "session_loss":
            applied = noted = "session_404"
        elif drawn in CRASH_POINTS:
            if directive is not None:
                directive.write_text(drawn)
                applied, noted = None, f"server:{drawn}"
            else:
                applied = noted = "crash_before" if drawn == "after_begin" else "crash_after"
        if self.fault_file is not None:
            entry = {"n": n, "tool": params.get("name"), "drawn": drawn, "applied": noted,
                     "arguments": params.get("arguments")}
            with self.fault_file.open("a") as out:
                out.write(json.dumps(entry, sort_keys=True) + "\n")
        return applied

    def log(self, line: str) -> None:
        if self.log_file is not None:
            with self.log_file.open("a") as out:
                out.write(line + "\n")

    def fires(self, message: Any) -> bool:
        if self.mode == "none" or self.fault_file is None or self.fault_file.exists():
            return False
        if not self._targets(message):
            return False
        self.fault_file.write_text(self.mode)
        return True

    def _targets(self, message: Any) -> bool:
        params = message.get("params") if isinstance(message, dict) else None
        return (
            isinstance(params, dict)
            and message.get("method") == "tools/call"
            and params.get("name") == self.tool
        )

    def pick(self, message: Any) -> str | None:
        """The fault for this POST: in repeat mode the cycle's next one on every K-th call."""
        if self.mode == "random":
            return self.draw(message)
        if self.mode != "repeat":
            return self.mode if self.fires(message) else None
        if not self._targets(message):
            return None
        self.calls += 1
        if self.calls % self.every:
            return None
        fault = self.cycle[(self.calls // self.every - 1) % len(self.cycle)]
        if fault == "none":
            return None
        if self.fault_file is not None:
            arguments = message["params"].get("arguments")
            with self.fault_file.open("a") as out:
                out.write(f"{fault} {json.dumps(arguments, sort_keys=True)}\n")
        return fault

    async def handle(self, client_r: asyncio.StreamReader, client_w: asyncio.StreamWriter) -> None:
        try:
            await self._handle(client_r, client_w)
        except (ConnectionError, asyncio.IncompleteReadError):
            pass
        finally:
            client_w.close()

    async def _handle(self, client_r: asyncio.StreamReader, client_w: asyncio.StreamWriter) -> None:
        head = await client_r.readuntil(b"\r\n\r\n")
        lines = head.decode("latin-1").split("\r\n")
        request_line, header_lines = lines[0], [h for h in lines[1:] if h]
        headers = {
            h.split(":", 1)[0].strip().lower(): h.split(":", 1)[1].strip() for h in header_lines
        }
        length = int(headers.get("content-length", "0"))
        body = await client_r.readexactly(length) if length else b""
        message: Any = None
        if body:
            try:
                message = json.loads(body)
            except ValueError:
                message = None
        method = message.get("method") if isinstance(message, dict) else None
        params = message.get("params") if isinstance(message, dict) else None
        tool = params.get("name") if isinstance(params, dict) else None
        fault = self.pick(message) if request_line.startswith("POST") else None
        stale = False
        if self.mode == "stale_listing" and method == "tools/list":
            self.listings += 1
            stale = self.listings <= 1
            if stale and self.fault_file is not None:
                self.fault_file.write_text("stale_listing")
        self.log(f"{method or request_line.split(' ')[0]} {tool or '-'} {fault or 'pass'}")
        if fault in ("kill_before", "crash_before"):
            if fault == "crash_before":
                self.kill_server()
            client_w.transport.abort()
            return
        if fault == "session_404":
            body = json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": message.get("id") if isinstance(message, dict) else None,
                    "error": {"code": -32001, "message": "Session not found (TEST-ONLY fault)"},
                }
            ).encode()
            client_w.write(
                b"HTTP/1.1 404 Not Found\r\nContent-Type: application/json\r\n"
                + f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode()
                + body
            )
            await client_w.drain()
            return
        if fault == "http_503_before":
            client_w.write(
                b"HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\n"
                b"Connection: close\r\n\r\n"
            )
            await client_w.drain()
            return
        if fault in ("rpc_internal_error", "rpc_internal_error_sse", "rpc_nonconformant"):
            body = json.dumps(
                {
                    "jsonrpc": "1.0",
                    "id": message.get("id") if isinstance(message, dict) else None,
                    "result": {"content": [{"type": "text", "text": "nonconformant"}]},
                }
                if fault == "rpc_nonconformant"
                else {
                    "jsonrpc": "2.0",
                    "id": message.get("id") if isinstance(message, dict) else None,
                    "error": {"code": -32603, "message": "Internal error (TEST-ONLY fault)"},
                }
            ).encode()
            kind = "application/json"
            if fault == "rpc_internal_error_sse":
                kind, body = "text/event-stream", b"event: message\r\ndata: " + body + b"\r\n\r\n"
            client_w.write(
                f"HTTP/1.1 200 OK\r\nContent-Type: {kind}\r\n".encode()
                + f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode()
                + body
            )
            await client_w.drain()
            return
        if fault == "hang_before":
            await client_r.read()  # until the client gives up
            return
        if method == "tools/call":
            self.log(f"call {tool}")
        kept = [h for h in header_lines if h.split(":", 1)[0].strip().lower() != "connection"]
        upstream_head = "\r\n".join([request_line, *kept, "Connection: close", "", ""]).encode()
        up_r, up_w = await asyncio.open_connection(*self.upstream)
        try:
            up_w.write(upstream_head + body)
            await up_w.drain()
            if fault in ("lost_response", "http_502_after", "hang_after", "crash_after"):
                head, response = await _response_head(up_r)
                async for _ in _body(up_r, response):
                    pass  # the server's whole answer, discarded
                if fault in ("lost_response", "crash_after"):
                    if fault == "crash_after":
                        self.kill_server()
                    client_w.transport.abort()
                elif fault == "http_502_after":
                    client_w.write(
                        b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n"
                        b"Connection: close\r\n\r\n"
                    )
                    await client_w.drain()
                else:
                    await client_r.read()
                return
            if fault == "cut_stream":
                await self._cut(up_r, client_w, message)
                return
            if fault in ALTERED or stale:
                await self._alter(up_r, client_w, message, "stale_listing" if stale else fault)
                return
            head, response = await _response_head(up_r)
            client_w.write(head)
            await client_w.drain()
            async for piece in _body(up_r, response):
                client_w.write(piece)
                await client_w.drain()
        finally:
            up_w.close()

    async def _alter(
        self, up_r: asyncio.StreamReader, client_w: asyncio.StreamWriter, request: Any, how: str
    ) -> None:
        """Read the server's whole answer, alter the message that answers *request*, re-send it."""
        _, response = await _response_head(up_r)
        body = b"".join([piece async for piece in _body(up_r, response)])
        if "chunked" in response.get("transfer-encoding", "").lower():
            body = _dechunk(body)
        answer_id = request.get("id") if isinstance(request, dict) else None
        stream = "text/event-stream" in response.get("content-type", "").lower()
        if stream:
            events = body.decode().replace("\r\n", "\n").split("\n\n")
            out: list[str] = []
            for event in events:
                data = [ln[5:].strip() for ln in event.split("\n") if ln.startswith("data:")]
                if not data or not _answers(event, answer_id):
                    out.append(event)
                    continue
                for text in _altered(data[0], how, self.tool):
                    out.append("event: message\ndata: " + text)
            body = "\n\n".join(out).encode()
        else:
            body = "".join(_altered(body.decode(), how, self.tool)).encode()
        status = response[":status"]
        kind = response.get("content-type", "application/json")
        extra = "".join(f"{k}: {v}\r\n" for k, v in response.items() if k in ("mcp-session-id",))
        client_w.write(
            f"{status}\r\nContent-Type: {kind}\r\n{extra}".encode()
            + f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode()
            + body
        )
        await client_w.drain()

    async def _cut(
        self, up_r: asyncio.StreamReader, client_w: asyncio.StreamWriter, request: Any
    ) -> None:
        """Relay an event stream up to the event that answers *request*, then cut it."""
        head, response = await _response_head(up_r)
        if (
            "text/event-stream" not in response.get("content-type", "").lower()
            or "chunked" not in response.get("transfer-encoding", "").lower()
        ):
            async for _ in _body(up_r, response):
                pass
            client_w.transport.abort()  # a JSON answer: lost whole
            return
        client_w.write(head)
        await client_w.drain()
        answer_id = request.get("id") if isinstance(request, dict) else None
        text = ""
        while True:
            size_line = await up_r.readuntil(b"\r\n")
            size = int(size_line.strip().split(b";")[0], 16)
            if size == 0:
                break
            chunk = await up_r.readexactly(size)
            await up_r.readexactly(2)
            text += chunk.decode()
            # Events end at a blank line; servers write CRLF or LF line ends.
            while (end := _EVENT_END.search(text)) is not None:
                event, text = text[: end.end()], text[end.end() :]
                if _answers(event, answer_id):
                    client_w.transport.abort()  # mid-stream: no answer, no end of stream
                    return
                data = event.encode()
                client_w.write(f"{len(data):x}\r\n".encode() + data + b"\r\n")
                await client_w.drain()
        client_w.transport.abort()


_EVENT_END = re.compile(r"\r?\n\r?\n")


async def _response_head(up_r: asyncio.StreamReader) -> tuple[bytes, dict[str, str]]:
    """The answer's status line and headers, ``Connection: close`` in place of its own."""
    raw = await up_r.readuntil(b"\r\n\r\n")
    lines = raw.decode("latin-1").split("\r\n")
    status, header_lines = lines[0], [h for h in lines[1:] if h]
    headers = {h.split(":", 1)[0].strip().lower(): h.split(":", 1)[1].strip() for h in header_lines}
    headers[":status"] = status
    kept = [h for h in header_lines if h.split(":", 1)[0].strip().lower() != "connection"]
    return "\r\n".join([status, *kept, "Connection: close", "", ""]).encode(), headers


async def _body(up_r: asyncio.StreamReader, headers: dict[str, str]) -> AsyncIterator[bytes]:
    """The answer's body as sent (chunk framing kept), ending where its framing ends it."""
    code = (headers[":status"].split(" ") + [""])[1]
    if "chunked" in headers.get("transfer-encoding", "").lower():
        while True:
            size_line = await up_r.readuntil(b"\r\n")
            size = int(size_line.strip().split(b";")[0], 16)
            if size == 0:
                trailer = b""
                while (line := await up_r.readuntil(b"\r\n")) != b"\r\n":
                    trailer += line
                yield size_line + trailer + b"\r\n"
                return
            yield size_line + await up_r.readexactly(size + 2)
    elif "content-length" in headers:
        length = int(headers["content-length"])
        if length:
            yield await up_r.readexactly(length)
    elif code.startswith("1") or code in ("204", "304"):
        return
    else:
        while chunk := await up_r.read(65536):  # framed by the end of the connection
            yield chunk


def _answers(event: str, answer_id: Any) -> bool:
    for line in event.splitlines():
        if line.startswith("data:"):
            try:
                message = json.loads(line[5:].strip())
            except ValueError:
                return False
            return (
                isinstance(message, dict)
                and message.get("id") == answer_id
                and ("result" in message or "error" in message)
            )
    return False


def _dechunk(raw: bytes) -> bytes:
    """A chunked body as ``_body`` yields it (framing kept), without its framing."""
    out, rest = b"", raw
    while rest:
        size_line, rest = rest.split(b"\r\n", 1)
        size = int(size_line.split(b";")[0], 16)
        if size == 0:
            break
        out, rest = out + rest[:size], rest[size + 2 :]
    return out


def _altered(text: str, how: str, tool: str) -> list[str]:
    """The answer *text* (one JSON-RPC message) after the fault: zero, one or two texts."""
    if how == "dup_answer":
        return [text, text]
    if how == "garbage_answer":
        return ["<<TEST-ONLY: an answer that is not JSON>>"]
    if how == "truncated_answer":
        return [text[: max(1, len(text) // 2)]]
    message = json.loads(text)
    if how == "nonconformant_answer":
        return [json.dumps({**message, "jsonrpc": "1.0"})]
    # stale_listing: the tool's first input property capitalised
    for entry in (message.get("result") or {}).get("tools") or []:
        schema = entry.get("inputSchema") if isinstance(entry, dict) else None
        properties = schema.get("properties") if isinstance(schema, dict) else None
        if entry.get("name") != tool or not isinstance(properties, dict) or not properties:
            continue
        first = next(iter(properties))
        renamed = first[:1].upper() + first[1:]
        schema["properties"] = {(renamed if k == first else k): v for k, v in properties.items()}
        if isinstance(schema.get("required"), list):
            schema["required"] = [renamed if r == first else r for r in schema["required"]]
    return [json.dumps(message)]


async def serve(args: argparse.Namespace) -> None:
    proxy = Proxy(args)
    host, _, port = args.listen.rpartition(":")
    server = await asyncio.start_server(proxy.handle, host, int(port))
    async with server:
        await server.serve_forever()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--listen", required=True)
    parser.add_argument("--upstream", required=True, help="host:port of the MCP server")
    parser.add_argument("--mode", choices=MODES, default="none")
    parser.add_argument("--tool", default="")
    parser.add_argument("--fault-file")
    parser.add_argument("--log")
    parser.add_argument("--every", type=int, default=0, help="repeat: fault every K-th call")
    parser.add_argument("--cycle", default="", help="repeat: the modes, comma-separated")
    parser.add_argument("--q", type=float, default=0.0, help="random: fault probability")
    parser.add_argument("--seed", default="0", help="random: the run's seed")
    parser.add_argument("--classes", default="", help="random: the classes, comma-separated")
    parser.add_argument("--directive-dir", help="random: directed crash points (keyed calls)")
    parser.add_argument("--server-pidfile", help="random: the server's pid (unkeyed crashes)")
    args = parser.parse_args(argv)
    if args.mode == "random":
        classes = [c for c in args.classes.split(",") if c]
        if not classes or any(c not in RANDOM_CLASSES for c in classes):
            parser.error(f"random needs --classes of {', '.join(RANDOM_CLASSES)}")
    if args.mode == "repeat":
        cycle = [m for m in args.cycle.split(",") if m]
        if args.every < 1 or not cycle or any(m not in CYCLABLE for m in cycle):
            parser.error(f"repeat needs --every >= 1 and --cycle of {', '.join(CYCLABLE)}")
    asyncio.run(serve(args))
    return 0


if __name__ == "__main__":
    sys.exit(main())
