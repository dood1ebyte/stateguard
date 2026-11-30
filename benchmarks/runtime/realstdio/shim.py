"""
TEST-ONLY fault shim for an MCP server over stdio. It runs the server as its child and passes
newline-delimited JSON-RPC both ways; on the first ``tools/call`` of ``--tool`` (once per
``--fault-file``, across restarts) it injects ``--mode``:

  none        pass everything
  kill_before the call is never forwarded; the shim and its server exit (not executed)
  lost_exit   the call runs; its answer is dropped and the shim and server exit (executed,
              answer lost)
  hang        the call runs; its answer is dropped and the shim stays silent (executed, no
              answer)
  transient   the shim answers a JSON-RPC error itself; the call is never forwarded
  slow        the call runs; its answer reaches the client --slow seconds late (a slow answer)

Adversarial modes (the failure taxonomy's J, H, C and B; the call always runs):

  duplicate     its answer is sent twice (J: a duplicate response)
  garbage       its answer is replaced by a line that is not JSON (H: result integrity)
  truncated     its answer is cut off half-way (H: not valid JSON)
  nonconformant its answer says "jsonrpc": "1.0" (C: protocol conformance)
  stale_listing the first two tools/list answers show --tool with its first input property
                capitalised -- a schema the server no longer serves (B: a stale listing). With
                a relay those are its own listing and the client's; later listings are true.

Repeated faults (``--mode repeat --every K --cycle MODE,MODE,...``; R2): every K-th ``tools/call``
of --tool that reaches the shim, a relay's resends included, gets the cycle's next mode (``none``:
it passes). The count is kept in ``<fault-file>.count`` across restarts; each fault appends
``<mode> <the call's arguments as JSON>`` to --fault-file.

Random faults (``--mode random --q Q --seed S --classes C,C,... [--directive-dir D]``; Phase 2
S6): every ``tools/call`` that reaches the shim (any tool, a relay's resends included) is one
attempt. Attempt n (counted in ``<fault-file>.count`` across restarts) draws from
``random.Random(f"{S}:{n}")``: a fault with probability Q, its class uniform over C. The crash
points (after_begin, after_effect, after_record) on an attempt carrying an idempotency key are
the server's own (``STATEGUARD_FAULT=directed``): the shim writes the point into
``D/<fault_directive_name(key)>`` and forwards the call. On an attempt without a key there is no
key record, so they are what the injector's fault-only mode does: after_begin kills the server
before the handler (``kill_before``), the others after it (``lost_exit``). Each attempt appends a
JSON line to --fault-file: ``{"n", "tool", "drawn", "applied", "arguments"}``.

``--log`` gets ``call <tool>`` for each call that reached the server, and ``fault <mode>``.

    shim.py --mode M --tool T --fault-file F [--log L] -- SERVER ARGV...
"""

from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import sys
import threading
from pathlib import Path
from typing import IO, Any

from stateguard.adapters.mcp.idempotency import IDEMPOTENCY_KEY as KEY_META
from stateguard.adapters.mcp.inject import fault_directive_name

#: The server-side crash points (random mode): directed for keyed attempts.
CRASH_POINTS = ("after_begin", "after_effect", "after_record")


def _log(path: Path | None, line: str) -> None:
    if path is not None:
        with path.open("a") as out:
            out.write(line + "\n")


def main() -> int:
    split = sys.argv.index("--")
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", default="none")
    parser.add_argument("--tool", default="")
    parser.add_argument("--fault-file")
    parser.add_argument("--log")
    parser.add_argument("--slow", type=float, default=5.0)
    parser.add_argument("--every", type=int, default=0)
    parser.add_argument("--cycle", default="")
    parser.add_argument("--q", type=float, default=0.0)
    parser.add_argument("--seed", default="0")
    parser.add_argument("--classes", default="")
    parser.add_argument("--directive-dir")
    args = parser.parse_args(sys.argv[1:split])
    server_argv = sys.argv[split + 1 :]
    log = Path(args.log) if args.log else None
    flag = Path(args.fault_file) if args.fault_file else None
    child = subprocess.Popen(server_argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    assert child.stdin is not None and child.stdout is not None
    out_lock = threading.Lock()
    watched: dict[str, str] = {}  # request id -> the fault its answer meets
    stale: set[str] = set()  # ids of tools/list requests answered with the stale schema
    listings = [0]
    # Once per fault file: a restarted shim (the file exists) serves true listings.
    stale_armed = args.mode == "stale_listing" and flag is not None and not flag.exists()

    def write(stream: IO[bytes], line: bytes) -> None:
        with out_lock:
            stream.write(line if line.endswith(b"\n") else line + b"\n")
            stream.flush()

    def die() -> None:
        child.kill()
        os._exit(1)

    def fires(message: Any) -> bool:
        if args.mode == "none" or flag is None or flag.exists():
            return False
        params = message.get("params") if isinstance(message, dict) else None
        if not (
            isinstance(params, dict)
            and message.get("method") == "tools/call"
            and params.get("name") == args.tool
        ):
            return False
        flag.write_text(args.mode)
        _log(log, f"fault {args.mode}")
        return True

    cycle = [m for m in args.cycle.split(",") if m]
    counter = Path(f"{flag}.count") if flag is not None else None

    classes = [c for c in args.classes.split(",") if c]

    def draw(message: Any) -> str | None:
        """Random mode: this attempt's independent draw, and what the shim does with it."""
        assert counter is not None and flag is not None and classes
        params = message.get("params") if isinstance(message.get("params"), dict) else {}
        n = int(counter.read_text()) + 1 if counter.exists() else 1
        counter.write_text(str(n))
        rng = random.Random(f"{args.seed}:{n}")
        drawn = rng.choice(classes) if rng.random() < args.q else None
        meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
        key = meta.get(KEY_META)
        directive = (
            Path(args.directive_dir) / fault_directive_name(key)
            if args.directive_dir and isinstance(key, str)
            else None
        )
        if directive is not None:
            directive.unlink(missing_ok=True)  # an earlier attempt's, never reached
        applied, noted = drawn, drawn
        if drawn in CRASH_POINTS:
            if directive is not None:
                directive.write_text(drawn)
                applied, noted = None, f"server:{drawn}"  # the server crashes itself there
            else:
                applied = noted = "kill_before" if drawn == "after_begin" else "lost_exit"
        entry = {"n": n, "tool": params.get("name"), "drawn": drawn, "applied": noted,
                 "arguments": params.get("arguments")}
        with flag.open("a") as out:
            out.write(json.dumps(entry, sort_keys=True) + "\n")
        if drawn is not None:
            _log(log, f"fault {drawn}")
        return applied

    def pick(message: Any) -> str | None:
        """The fault for this tools/call: once per fault file, or (repeat) every K-th call."""
        if args.mode == "random":
            return draw(message)
        if args.mode != "repeat":
            return args.mode if fires(message) else None
        params = message.get("params") if isinstance(message, dict) else None
        if not (isinstance(params, dict) and params.get("name") == args.tool):
            return None
        assert counter is not None and flag is not None and args.every > 0 and cycle
        count = int(counter.read_text()) + 1 if counter.exists() else 1
        counter.write_text(str(count))
        if count % args.every:
            return None
        mode = cycle[(count // args.every - 1) % len(cycle)]
        if mode == "none":
            return None
        with flag.open("a") as out:
            out.write(f"{mode} {json.dumps(params.get('arguments'), sort_keys=True)}\n")
        _log(log, f"fault {mode}")
        return mode

    def from_server() -> None:
        assert child.stdout is not None
        for line in child.stdout:
            try:
                message = json.loads(line)
            except ValueError:
                message = None
            key = json.dumps(message.get("id")) if isinstance(message, dict) else None
            if key is not None and key in stale and "method" not in message:
                stale.discard(key)
                write(sys.stdout.buffer, json.dumps(_stale(message, args.tool)).encode())
                continue
            if key is not None and key in watched and "method" not in message:
                mode = watched.pop(key)
                if mode == "lost_exit":
                    die()
                if mode == "slow":
                    threading.Timer(args.slow, write, (sys.stdout.buffer, line)).start()
                if mode == "duplicate":
                    write(sys.stdout.buffer, line)
                    write(sys.stdout.buffer, line)
                if mode == "garbage":
                    write(sys.stdout.buffer, b"<<TEST-ONLY: an answer that is not JSON>>")
                if mode == "truncated":
                    write(sys.stdout.buffer, line.rstrip(b"\n")[: max(1, len(line) // 2)])
                if mode == "nonconformant":
                    write(sys.stdout.buffer, json.dumps({**message, "jsonrpc": "1.0"}).encode())
                continue  # hang: the answer is dropped, and nothing more is said about it
            write(sys.stdout.buffer, line)
        os._exit(child.wait())

    threading.Thread(target=from_server, daemon=True).start()
    for line in sys.stdin.buffer:
        try:
            message = json.loads(line)
        except ValueError:
            message = None
        is_call = isinstance(message, dict) and message.get("method") == "tools/call"
        name = message.get("params", {}).get("name") if is_call else None
        if stale_armed and isinstance(message, dict) and message.get("method") == "tools/list":
            listings[0] += 1
            if listings[0] <= 2 and flag is not None:
                stale.add(json.dumps(message.get("id")))
                flag.write_text("stale_listing")
                _log(log, "fault stale_listing")
        fault = pick(message) if is_call else None
        if fault is not None:
            if fault == "kill_before":
                die()
            if fault == "transient":
                error = {"code": -32603, "message": "transient failure (TEST-ONLY fault)"}
                write(
                    sys.stdout.buffer,
                    json.dumps(
                        {"jsonrpc": "2.0", "id": message.get("id"), "error": error}
                    ).encode(),
                )
                continue
            watched[json.dumps(message.get("id"))] = fault
        if is_call:
            _log(log, f"call {name}")
        write(child.stdin, line)
    child.stdin.close()
    return child.wait()


def _stale(message: dict[str, Any], tool: str) -> dict[str, Any]:
    """The listing with *tool*'s first input property capitalised (a schema since changed)."""
    result = message.get("result")
    tools = result.get("tools") if isinstance(result, dict) else None
    for entry in tools if isinstance(tools, list) else []:
        schema = entry.get("inputSchema") if isinstance(entry, dict) else None
        properties = schema.get("properties") if isinstance(schema, dict) else None
        if entry.get("name") != tool or not isinstance(properties, dict) or not properties:
            continue
        first = next(iter(properties))
        renamed = first[:1].upper() + first[1:]
        schema["properties"] = {
            (renamed if name == first else name): value for name, value in properties.items()
        }
        if isinstance(schema.get("required"), list):
            schema["required"] = [renamed if r == first else r for r in schema["required"]]
    return message


if __name__ == "__main__":
    sys.exit(main())
