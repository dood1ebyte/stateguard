"""
An in-process rig for driving the stdio relay against a scripted MCP server.

    client (this module)  ->  StdioRelay (stateguard.relay.stdio)  ->  ScriptedServer
                          <-                                             <-

Everything runs in one process over OS pipes, on threads, so a test or a
measurement run can:

* inject faults into the *server* (``ScriptedServer(faults=...)``): an error
  result, a dropped response, a closed pipe, garbage, a duplicate response;
* inject faults into *StateGuard* (patch the relay's registry) and check that
  the relay fails open;
* count what the server actually **executed** -- the ground truth for
  duplicate-execution and phantom-success measurements, which a client-side
  view cannot see.

The server speaks the shapes of protocol 2026-07-28 (``server/discover``,
``tools/list``, ``tools/call``, results carrying ``resultType``) and the
``initialize`` handshake, which it simply acknowledges. It is a fixture, not
an MCP implementation.

Deterministic: no clocks in decisions, no randomness here. Fault schedules
are supplied by the caller (see ``faults.py`` for the seeded ones).
"""

from __future__ import annotations

import contextlib
import json
import os
import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import IO, Any

ROOT = Path(__file__).resolve().parents[2]
RELAY_PATH = ROOT / "examples" / "mcp" / "stdio_proxy.py"
PROTOCOL_VERSION = "2026-07-28"
META = {"io.modelcontextprotocol/protocolVersion": PROTOCOL_VERSION}


def load_relay_module() -> Any:
    """The stdio relay module, :mod:`stateguard.relay.stdio` (``examples/mcp/stdio_proxy.py``
    is a thin wrapper around the same module)."""
    from stateguard.relay import stdio

    return stdio


# ---------------------------------------------------------------------------
# Server-side faults
# ---------------------------------------------------------------------------


class ServerAction(StrEnum):
    """What the scripted server does with one ``tools/call``."""

    NORMAL = "normal"  # execute, answer
    TOOL_ERROR = "tool_error"  # execute, answer isError: true
    REJECT_ARGUMENTS = "reject_arguments"  # do not execute, answer isError (validation)
    DROP_RESPONSE = "drop_response"  # execute, never answer (ambiguous completion)
    CLOSE_BEFORE_EXECUTE = "close_before_execute"  # close the pipe, nothing executed
    CLOSE_AFTER_EXECUTE = "close_after_execute"  # execute, then close the pipe
    GARBAGE = "garbage"  # execute, answer bytes that are not JSON
    NONCONFORMANT = "nonconformant"  # execute, answer a result that says "jsonrpc": "1.0"
    DUPLICATE_RESPONSE = "duplicate_response"  # execute once, answer twice
    HANG_BEFORE_EXECUTE = "hang_before_execute"  # never execute, never answer
    TRANSIENT_ERROR = "transient_error"  # do not execute, answer isError (temporary)
    AUTH_EXPIRED = "auth_expired"  # do not execute, answer a JSON-RPC auth error
    INTERNAL_ERROR = "internal_error"  # do not execute, answer a JSON-RPC -32603
    # a layer in front of the tool and its keys (a gateway, a wrapper) answers -32603, before
    # any key is looked up; nothing executed (D15)
    GATEWAY_ERROR = "gateway_error"
    # the process dies before the call reaches the tool or its keys (a crash loop; D16)
    CLOSE_BEFORE_KEY = "close_before_key"
    # a layer in front of the keys swallows the request: nothing executed, never answered (D17)
    DROP_BEFORE_KEY = "drop_before_key"
    # a layer in front of the keys holds the request DELAY_SECONDS, then passes it on (D17)
    SLOW_GATEWAY = "slow_gateway"
    DELAYED_RESPONSE = "delayed_response"  # execute, answer correctly after DELAY_SECONDS
    # execute, answer success with structuredContent breaking the tool's
    # outputSchema (the definition's "x-bad-structured")
    BAD_STRUCTURED = "bad_structured"


#: How late a DELAYED_RESPONSE answer is.
DELAY_SECONDS = 0.45


@dataclass
class ServerCall:
    """One ``tools/call`` as the server saw it."""

    index: int
    name: str
    arguments: Any
    message: dict[str, Any]


#: Decides the server's action for each call. Default: always NORMAL.
FaultPlan = Callable[[ServerCall], ServerAction]


@dataclass
class ServerTool:
    """A tool the scripted server exposes."""

    definition: dict[str, Any]

    @property
    def name(self) -> str:
        return str(self.definition["name"])

    def accepts(self, arguments: Any) -> bool:
        """
        The server's own argument check: required present, no undeclared key
        when ``additionalProperties`` is false, declared primitive types match.

        Deliberately simple and independent of StateGuard -- it plays the part
        of the real server's validator, so it must not share code with the
        thing being measured.
        """
        schema = self.definition.get("inputSchema") or {}
        if not isinstance(arguments, dict):
            return False
        properties = schema.get("properties") or {}
        for name in schema.get("required") or []:
            if name not in arguments:
                return False
        if schema.get("additionalProperties") is False and set(arguments) - set(properties):
            return False
        types = {
            "string": (str,),
            "integer": (int,),
            "number": (int, float),
            "boolean": (bool,),
            "array": (list,),
            "object": (dict,),
        }
        for name, value in arguments.items():
            sub = properties.get(name)
            if not isinstance(sub, dict):
                continue
            expected = sub.get("type")
            if isinstance(expected, str) and expected in types:
                ok = isinstance(value, types[expected])
                if expected in ("integer", "number") and isinstance(value, bool):
                    ok = False
                if not ok:
                    return False
            if "enum" in sub and value not in sub["enum"]:
                return False
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if "minimum" in sub and value < sub["minimum"]:
                    return False
                if "maximum" in sub and value > sub["maximum"]:
                    return False
        return True


@dataclass
class ScriptedServer:
    """
    A deterministic MCP server on a pair of byte streams. Run with ``serve()``
    on a thread; it returns when its input closes or a fault closes it.
    """

    tools: list[ServerTool]
    faults: FaultPlan = field(default=lambda call: ServerAction.NORMAL)
    #: Every call the server *executed*, in order -- the side-effect ledger.
    executed: list[ServerCall] = field(default_factory=list)
    #: Every line the server received, raw.
    received: list[bytes] = field(default_factory=list)
    #: Answer tools/* with an error until initialize + notifications/initialized
    #: (an initialize-era server, for testing handshake replay after a restart).
    require_initialize: bool = False
    #: Set by kill(): the process is gone and processes nothing more.
    dead: bool = False
    #: Called with every call whose action is not NORMAL -- what a recording
    #: of a fault-injection run stores as its ground truth.
    on_fault: Callable[[ServerCall, ServerAction], None] | None = None
    #: An ``IdempotencyStore`` shared by every process of this server (durable
    #: across restarts): its tools advertise idempotency keys, and a keyed call
    #: is recorded as started *before* anything else happens -- so a fault
    #: before execution leaves the key in doubt, never free to run again.
    idempotency: Any = None
    #: Tools that advertise keys (None: all of them).
    keyed_tools: frozenset[str] | None = None
    _own_store: Any = None
    _initialized: bool = False
    _writer: Any = None
    _calls: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def kill(self) -> None:
        """The process dies: stop processing, close stdout (the relay sees EOF)."""
        self.dead = True
        if self._writer is not None:
            with contextlib.suppress(OSError):
                self._writer.close()

    def set_tools(self, tools: list[ServerTool]) -> None:
        """Swap the listing (schema drift mid-run). No notification is sent."""
        with self._lock:
            self.tools = list(tools)

    def serve(self, reader: IO[bytes], writer: IO[bytes]) -> None:
        self._writer = writer
        try:
            for line in reader:
                if self.dead:
                    break  # a dead process reads nothing
                self.received.append(line)
                if not self._handle(line, writer):
                    break
        finally:
            with contextlib.suppress(OSError):
                writer.close()

    def _write(self, writer: IO[bytes], payload: bytes) -> None:
        writer.write(payload if payload.endswith(b"\n") else payload + b"\n")
        writer.flush()

    def _reply(self, writer: IO[bytes], identifier: Any, result: dict[str, Any]) -> None:
        self._write(
            writer,
            json.dumps({"jsonrpc": "2.0", "id": identifier, "result": result}).encode(),
        )

    def _handle(self, line: bytes, writer: IO[bytes]) -> bool:
        try:
            message = json.loads(line)
        except ValueError:
            return True
        if isinstance(message, dict) and message.get("method") == "notifications/initialized":
            self._initialized = True
        if not isinstance(message, dict) or "method" not in message or "id" not in message:
            return True  # notifications, responses: nothing to answer
        method, identifier = message["method"], message["id"]
        params = message.get("params") or {}
        if self.require_initialize and method.startswith("tools/") and not self._initialized:
            self._write(
                writer,
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": identifier,
                        "error": {"code": -32002, "message": "Server not initialized"},
                    }
                ).encode(),
            )
            return True
        if method == "initialize":
            self._reply(
                writer,
                identifier,
                {
                    "protocolVersion": params.get("protocolVersion", PROTOCOL_VERSION),
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "scripted", "version": "1"},
                },
            )
            return True
        if method == "server/discover":
            self._reply(
                writer,
                identifier,
                {
                    "resultType": "complete",
                    "supportedVersions": [PROTOCOL_VERSION],
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "scripted", "version": "1"},
                },
            )
            return True
        if method == "tools/list":
            with self._lock:
                listing = [self._advertised(tool.definition) for tool in self.tools]
            self._reply(writer, identifier, {"resultType": "complete", "tools": listing})
            return True
        if method == "tools/call":
            return self._call(identifier, params, message, writer)
        self._write(
            writer,
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": identifier,
                    "error": {"code": -32601, "message": f"unknown method {method}"},
                }
            ).encode(),
        )
        return True

    def _advertised(self, definition: dict[str, Any]) -> dict[str, Any]:
        if self.idempotency is None or (
            self.keyed_tools is not None and definition.get("name") not in self.keyed_tools
        ):
            return definition
        from stateguard.adapters.mcp.idempotency import IDEMPOTENCY_CAPABILITY

        meta = {**(definition.get("_meta") or {}), IDEMPOTENCY_CAPABILITY: {"version": 1}}
        return {**definition, "_meta": meta}

    def _call(
        self, identifier: Any, params: dict[str, Any], message: dict[str, Any], writer: IO[bytes]
    ) -> bool:
        if not isinstance(params, dict):
            # A malformed call (S7.3 R3): this fixture answers it -32602, as a server should.
            writer.write(json.dumps({"jsonrpc": "2.0", "id": identifier, "error": {
                "code": -32602, "message": "params must be an object"}}).encode() + b"\n")
            writer.flush()
            return True
        name, arguments = params.get("name"), params.get("arguments")
        with self._lock:
            call = ServerCall(self._calls, str(name), arguments, message)
            self._calls += 1
            tool = next((t for t in self.tools if t.name == name), None)
        action = self.faults(call)
        if action is not ServerAction.NORMAL and self.on_fault is not None:
            self.on_fault(call, action)
        if action is ServerAction.CLOSE_BEFORE_KEY:
            self.dead = True
            return False
        if action is ServerAction.DROP_BEFORE_KEY:
            return True
        if action is ServerAction.SLOW_GATEWAY:
            time.sleep(DELAY_SECONDS)
        if action is ServerAction.GATEWAY_ERROR:
            self._write(
                writer,
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": identifier,
                        "error": {"code": -32603, "message": "Internal error (gateway)"},
                    }
                ).encode(),
            )
            return True
        key = self._begin_key(identifier, str(name), arguments, message, writer)
        if key is False:
            return True  # answered from the store; nothing executed

        if action is ServerAction.CLOSE_BEFORE_EXECUTE:
            self.dead = True
            return False
        if action is ServerAction.HANG_BEFORE_EXECUTE:
            return True
        if action is ServerAction.TRANSIENT_ERROR:
            self._free_key(key)
            self._reply(writer, identifier, _error_result(f"{name}: temporarily unavailable"))
            return True
        if action is ServerAction.INTERNAL_ERROR:
            self._free_key(key)
            self._write(
                writer,
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": identifier,
                        "error": {"code": -32603, "message": "Internal error"},
                    }
                ).encode(),
            )
            return True
        if action is ServerAction.AUTH_EXPIRED:
            self._free_key(key)
            self._write(
                writer,
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": identifier,
                        "error": {"code": -32001, "message": "Unauthorized: token expired"},
                    }
                ).encode(),
            )
            return True
        if tool is None:
            self._free_key(key)
            self._reply(writer, identifier, _error_result(f"Unknown tool: {name}"))
            return True
        if action is ServerAction.REJECT_ARGUMENTS or not tool.accepts(arguments):
            self._free_key(key)
            self._reply(writer, identifier, _error_result(f"Invalid arguments for {name}"))
            return True

        self.executed.append(call)  # the side effect happens here
        if isinstance(key, str):
            # Recorded with the effect, before any answer or fault after it.
            self._store().complete(key, self._result_for(tool, str(name), arguments, action))
        if action is ServerAction.CLOSE_AFTER_EXECUTE:
            self.dead = True
            return False
        if action is ServerAction.DROP_RESPONSE:
            return True
        if action is ServerAction.GARBAGE:
            self._write(writer, b'{"jsonrpc": "2.0", "id": ' + json.dumps(identifier).encode())
            return True
        if action is ServerAction.NONCONFORMANT:
            result = self._result_for(tool, str(name), arguments, ServerAction.NORMAL)
            self._write(
                writer, json.dumps({"jsonrpc": "1.0", "id": identifier, "result": result}).encode()
            )
            return True
        if action is ServerAction.TOOL_ERROR:
            self._reply(writer, identifier, _error_result(f"{name} failed while executing"))
            return True
        result: dict[str, Any] = {
            "resultType": "complete",
            "content": [
                {"type": "text", "text": json.dumps({"tool": name, "arguments": arguments})}
            ],
            "isError": False,
        }
        if "outputSchema" in tool.definition:
            key = "x-bad-structured" if action is ServerAction.BAD_STRUCTURED else "x-structured"
            result["structuredContent"] = tool.definition.get(key, {})
        if action is ServerAction.DELAYED_RESPONSE:
            time.sleep(DELAY_SECONDS)
        self._reply(writer, identifier, result)
        if action is ServerAction.DUPLICATE_RESPONSE:
            self._reply(writer, identifier, result)
        return True

    def _begin_key(
        self, identifier: Any, name: str, arguments: Any, message: dict[str, Any], writer: IO[bytes]
    ) -> str | bool | None:
        """A keyed call to a keyed tool: the key (execute), or False (answered here)."""
        if self.idempotency is None or (
            self.keyed_tools is not None and name not in self.keyed_tools
        ):
            return None
        from stateguard.adapters.mcp.idempotency import (
            BeginStatus,
            Outcome,
            call_key,
            fingerprint,
            outcome_error,
        )

        key = call_key(message)
        if key is None:
            return None
        begun = self._store().begin(key, fingerprint(name, arguments), tool=name)
        if begun.status is BeginStatus.EXECUTE:
            return key
        if begun.status is BeginStatus.REPLAY:
            self._reply(writer, identifier, begun.result)
            return False
        outcome = {
            BeginStatus.IN_PROGRESS: Outcome.IN_PROGRESS,
            BeginStatus.IN_DOUBT: Outcome.IN_DOUBT,
            BeginStatus.EXPIRED: Outcome.EXPIRED,
            BeginStatus.MISMATCH: Outcome.REJECTED_MISMATCH,
        }[begun.status]
        self._write(writer, json.dumps(outcome_error(identifier, outcome, key)).encode())
        return False

    def _free_key(self, key: str | bool | None) -> None:
        """Answered without executing: free the key, as a real server's NotExecuted does."""
        if isinstance(key, str):
            self._store().abort(key)

    def _store(self) -> Any:
        """This process's own instance on the shared file: a dead one's keys are in doubt."""
        if self._own_store is None:
            from stateguard.adapters.mcp.idempotency import IdempotencyStore

            shared = self.idempotency
            self._own_store = IdempotencyStore(shared.path, scope=shared.scope)
        return self._own_store

    @staticmethod
    def _result_for(
        tool: ServerTool | None, name: str, arguments: Any, action: ServerAction
    ) -> dict[str, Any]:
        """The result this server answers for an executed call (what a store records)."""
        if action is ServerAction.TOOL_ERROR:
            return _error_result(f"{name} failed while executing")
        result: dict[str, Any] = {
            "resultType": "complete",
            "content": [
                {"type": "text", "text": json.dumps({"tool": name, "arguments": arguments})}
            ],
            "isError": False,
        }
        if tool is not None and "outputSchema" in tool.definition:
            key = "x-bad-structured" if action is ServerAction.BAD_STRUCTURED else "x-structured"
            result["structuredContent"] = tool.definition.get(key, {})
        return result


def _error_result(text: str) -> dict[str, Any]:
    return {"resultType": "complete", "content": [{"type": "text", "text": text}], "isError": True}


# ---------------------------------------------------------------------------
# The rig
# ---------------------------------------------------------------------------


class RelayMode(StrEnum):
    """Which arm the relay runs as."""

    PASSTHROUGH = "passthrough"  # StateGuard off: the raw baseline
    SHADOW = "shadow"
    AUTO = "auto"


class Rig:
    """
    Client <-> StdioRelay <-> ScriptedServer, in-process, over OS pipes.

    ``request()`` sends one JSON-RPC message from the client side and waits
    for the response with its id, or returns ``None`` after ``timeout``.
    """

    def __init__(
        self,
        server: ScriptedServer,
        mode: RelayMode = RelayMode.AUTO,
        *,
        unreadable: str = "forward",
        listing_wait: float | None = None,
        refresh_before_intervening: bool = True,
        call_deadline: float | None = None,
        effects: Any = None,
        retry: str = "shadow",
        server_factory: Callable[[], ScriptedServer] | None = None,
        max_restarts: int = 0,
        restart_policy: str = "idle-only",
        recorder: Any = None,
        reconcile: Any = None,
        attest_termination: bool = False,
        reread_unknown: bool = False,
        trust_read_only_hints: bool = False,
        deadline_scope: str = "all",
        idempotency_keys: bool = False,
        answer_timeout: float = 300.0,
        serialize_tools: tuple[str, ...] = (),
        serialize_wait: float = 30.0,
    ) -> None:
        from stateguard import ContractGuard, GuardConfig
        from stateguard.core.models.config import RepairMode

        relay_module = load_relay_module()
        self._relay_module = relay_module
        #: Restarts report ``scope_ended`` evidence -- naming the replaced
        #: server's executor identity -- when that server's serve thread (its
        #: whole executor, in-process) has been joined. Off by default: a
        #: factory that proves nothing reports nothing.
        self._attest_termination = attest_termination
        if listing_wait is not None:
            relay_module.LISTING_WAIT_SECONDS = listing_wait
        #: Every server process the relay has talked to, oldest first.
        self.servers: list[ScriptedServer] = [server]
        self._server_factory = server_factory
        self._server_threads: list[threading.Thread] = []
        self.audit: list[dict[str, Any]] = []
        self._responses: queue.Queue[dict[str, Any] | bytes] = queue.Queue()
        self._next_id = 0
        #: Every message the client received, in order (for duplicate detection).
        self.client_received: list[dict[str, Any] | bytes] = []
        #: Ids of the requests sent through ``request()``.
        self.sent_ids: list[Any] = []
        #: Set when the relay closed the client's stdin (the "server" exited).
        self.client_eof = threading.Event()

        c2r_r, c2r_w = os.pipe()
        r2c_r, r2c_w = os.pipe()
        r2s_r, r2s_w = os.pipe()
        s2r_r, s2r_w = os.pipe()
        self._client_w = os.fdopen(c2r_w, "wb")
        self._client_r = os.fdopen(r2c_r, "rb")

        repair_mode = RepairMode.SHADOW if mode is RelayMode.SHADOW else RepairMode.AUTO
        self._relay_client_out = os.fdopen(r2c_w, "wb")
        self.relay = relay_module.StdioRelay(
            ContractGuard.with_mcp(config=GuardConfig(mode=repair_mode)),
            os.fdopen(c2r_r, "rb"),
            self._relay_client_out,
            os.fdopen(r2s_w, "wb"),
            os.fdopen(s2r_r, "rb"),
            _AuditSink(self.audit),
            unreadable=unreadable,
            passthrough=mode is RelayMode.PASSTHROUGH,
            refresh_before_intervening=refresh_before_intervening,
            call_deadline=call_deadline,
            effects=effects,
            retry=retry,
            restart=self._restart if server_factory is not None else None,
            max_restarts=max_restarts,
            restart_policy=restart_policy,
            restart_backoff=0.0,
            recorder=recorder,
            reconcile=reconcile,
            executor=self.executor_name(0),
            reread_unknown=reread_unknown,
            trust_read_only_hints=trust_read_only_hints,
            deadline_scope=deadline_scope,
            idempotency_keys=idempotency_keys,
            answer_timeout=answer_timeout,
            serialize_tools=serialize_tools,
            serialize_wait=serialize_wait,
        )
        server_in, server_out = os.fdopen(r2s_r, "rb"), os.fdopen(s2r_w, "wb")
        first = threading.Thread(target=server.serve, args=(server_in, server_out), daemon=True)
        #: The serve thread of each server process, aligned with ``servers``.
        self._serve_threads: list[threading.Thread] = [first]
        self._threads = [
            first,
            threading.Thread(target=self._pump_client_side, daemon=True),
            threading.Thread(target=self.relay.pump_client, daemon=True),
            threading.Thread(target=self._pump_server_side, daemon=True),
            threading.Thread(target=self.relay.run_deadlines, daemon=True),
        ]
        for thread in self._threads:
            thread.start()

    @property
    def server(self) -> ScriptedServer:
        """The current server process."""
        return self.servers[-1]

    @property
    def all_executed(self) -> list[ServerCall]:
        """Everything executed, by every server process: the side-effect ledger."""
        return [call for server in self.servers for call in server.executed]

    @property
    def all_received(self) -> list[bytes]:
        return [line for server in self.servers for line in server.received]

    def kill_server(self) -> None:
        self.server.kill()

    @staticmethod
    def executor_name(index: int) -> str:
        """The executor identity the rig gives its *index*-th server process."""
        return f"rig-executor-{index}"

    def _restart(self) -> Any:
        """The relay's restart factory: a new server process on fresh pipes."""
        assert self._server_factory is not None
        from stateguard.adapters.mcp import TerminationEvidence

        replaced = len(self.servers) - 1
        evidence = TerminationEvidence.not_reported()
        if self._attest_termination:
            old = self._serve_threads[-1]
            old.join(timeout=2.0)
            if not old.is_alive():
                evidence = TerminationEvidence.scope_ended(
                    "in-process server: serve thread joined",
                    executor=self.executor_name(replaced),
                )
        server = self._server_factory()  # may raise: a failed restart
        r2s_r, r2s_w = os.pipe()
        s2r_r, s2r_w = os.pipe()
        thread = threading.Thread(
            target=server.serve,
            args=(os.fdopen(r2s_r, "rb"), os.fdopen(s2r_w, "wb")),
            daemon=True,
        )
        self.servers.append(server)
        self._serve_threads.append(thread)
        thread.start()
        self._server_threads.append(thread)
        return self._relay_module.Restarted(
            os.fdopen(r2s_w, "wb"),
            os.fdopen(s2r_r, "rb"),
            evidence,
            self.executor_name(len(self.servers) - 1),
        )

    def _pump_server_side(self) -> None:
        # As the real relay's process does when its server exits: stop, which
        # closes the client's stdout. Without this the client side never sees EOF.
        try:
            self.relay.pump_server()
        finally:
            with contextlib.suppress(OSError):
                self._relay_client_out.close()

    def wait_synced(self, count: int = 1, *, timeout: float = 5.0) -> bool:
        """Wait until the relay has synced *count* listings (passthrough: no-op)."""
        import time

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if sum(1 for e in self.audit if e.get("event") == "tools_synced") >= count:
                return True
            time.sleep(0.01)
        return False

    def _pump_client_side(self) -> None:
        try:
            for line in self._client_r:
                try:
                    message: dict[str, Any] | bytes = json.loads(line)
                except ValueError:
                    message = line  # bytes the client could not parse
                self.client_received.append(message)
                self._responses.put(message)
        finally:
            # EOF on the client's stdin: the client sees its server process end.
            self.client_eof.set()

    def send(self, message: dict[str, Any]) -> None:
        self._client_w.write((json.dumps(message) + "\n").encode())
        self._client_w.flush()

    def request(
        self, method: str, params: dict[str, Any] | None = None, *, timeout: float = 5.0
    ) -> dict[str, Any] | None:
        self._next_id += 1
        identifier = self._next_id
        self.sent_ids.append(identifier)
        self.send(
            {
                "jsonrpc": "2.0",
                "id": identifier,
                "method": method,
                "params": {**(params or {}), "_meta": dict(META)},
            }
        )
        return self.wait_for(identifier, timeout=timeout)

    def wait_for(self, identifier: Any, *, timeout: float) -> dict[str, Any] | None:
        deadline_waits = max(1, int(timeout / 0.05))
        for _ in range(deadline_waits):
            try:
                message = self._responses.get(timeout=0.05)
            except queue.Empty:
                continue
            if isinstance(message, dict) and message.get("id") == identifier:
                return message
        return None

    def call(self, name: str, arguments: Any, *, timeout: float = 5.0) -> dict[str, Any] | None:
        return self.request("tools/call", {"name": name, "arguments": arguments}, timeout=timeout)

    def close(self) -> None:
        """EOF from the client end; it propagates client -> relay -> server -> back."""
        with contextlib.suppress(OSError):
            self._client_w.close()
        for thread in self._threads:
            thread.join(timeout=2)
        self.leaked_threads = sum(1 for t in self._threads if t.is_alive())


class _AuditSink:
    """A text stream the relay can write JSON lines to, collected as dicts."""

    def __init__(self, into: list[dict[str, Any]]) -> None:
        self._into = into

    def write(self, text: str) -> int:
        for line in text.splitlines():
            if line.strip():
                self._into.append(json.loads(line))
        return len(text)

    def flush(self) -> None:
        pass
