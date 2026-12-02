"""
S7.3 reproductions (TEST-ONLY): three high-priority public failures (research/pfi/ANALYSIS.md),
each run raw and behind the stdio relay in the frozen recommended configuration (51f07a5, no keys:
these servers are not keyed), with a raw JSON-RPC client over stdio. Synthetic, controlled.

    repro.py OUT.json

- R1 (PFI-0087, python-sdk): two calls in flight with ids 1 and "1"; only id 1 is cancelled
  (notifications/cancelled). Correct: "1" is still answered.
- R2 (PFI-0009, python-sdk): the server closes its stdout and keeps running. Correct: the
  client is answered (or told the outcome is unknown) instead of waiting forever.
- R3 (PFI-0001, python-sdk): a tools/call whose params is not an object (fails JSON-RPC
  validation). Correct: the client gets an error, not silence.

Each case waits WAIT seconds for its answers; "no answer" means none came in that time.
"""

from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
PY = sys.executable
SERVERS = str(HERE / "repro_servers.py")
WAIT = 10.0
PROTOCOL = "2025-11-25"


class Client:
    def __init__(self, argv: list[str], env: dict[str, str]) -> None:
        self.proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, env=env)
        self.got: queue.Queue[dict[str, Any] | None] = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        assert self.proc.stdout is not None
        for raw in self.proc.stdout:
            try:
                message = json.loads(raw)
            except ValueError:
                continue
            if isinstance(message, dict):
                self.got.put(message)
        self.got.put(None)

    def send(self, message: dict[str, Any] | str) -> None:
        assert self.proc.stdin is not None
        line = message if isinstance(message, str) else json.dumps(message)
        try:
            self.proc.stdin.write(line.encode() + b"\n")
            self.proc.stdin.flush()
        except OSError:
            pass

    def answers(self, ids: list[Any], wait: float) -> dict[str, Any]:
        """The answer to each of *ids* (keyed by json.dumps(id)) within *wait* seconds."""
        out: dict[str, Any] = {}
        want = {json.dumps(i) for i in ids}
        deadline = time.monotonic() + wait
        while set(out) != want and time.monotonic() < deadline:
            try:
                message = self.got.get(timeout=max(0.01, deadline - time.monotonic()))
            except queue.Empty:
                break
            if message is None:
                break  # the stream ended
            key = json.dumps(message.get("id"))
            if key in want and ("result" in message or "error" in message):
                out[key] = message
        return out

    def handshake(self) -> None:
        self.send({"jsonrpc": "2.0", "id": "init", "method": "initialize", "params": {
            "protocolVersion": PROTOCOL, "capabilities": {},
            "clientInfo": {"name": "s7-repro", "version": "1"}}})
        assert self.answers(["init"], 20), "no initialize answer"
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.send({"jsonrpc": "2.0", "id": "list", "method": "tools/list", "params": {}})
        assert self.answers(["list"], 20), "no tools/list answer"

    def close(self) -> None:
        self.proc.kill()
        self.proc.wait(timeout=10)


def _summary(message: dict[str, Any] | None) -> str:
    if message is None:
        return "no answer"
    if "error" in message:
        data = message["error"].get("data") or {}
        state = data.get("io.stateguard/executionState") if isinstance(data, dict) else None
        return f"error {message['error'].get('code')}" + (f" ({state})" if state else "")
    content = message["result"].get("content") or [{}]
    text = content[0].get("text", "") if isinstance(content[0], dict) else ""
    return f"result {text!r}" + (" (isError)" if message["result"].get("isError") else "")


def command(kind: str, config: str, tmp: Path) -> list[str]:
    server = [PY, SERVERS, kind]
    if config == "raw":
        return server
    effects = tmp / "effects.json"
    effects.write_text(json.dumps({"tools": [{"name": "wait", "effect": "read_only"}]}))
    return [PY, "-m", "stateguard", "relay", "stdio", "--retry", "auto", "--restart", "2",
            "--restart-policy", "after-unknown", "--effects", str(effects),
            "--trust-read-only-hints", "--call-deadline", "2", "--audit",
            str(tmp / "audit.jsonl"), "--", *server]


def r1(client: Client) -> dict[str, str]:
    client.send({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                 "params": {"name": "wait", "arguments": {"seconds": 2, "tag": "numeric"}}})
    client.send({"jsonrpc": "2.0", "id": "1", "method": "tools/call",
                 "params": {"name": "wait", "arguments": {"seconds": 2, "tag": "string"}}})
    time.sleep(0.5)
    client.send({"jsonrpc": "2.0", "method": "notifications/cancelled",
                 "params": {"requestId": 1, "reason": "S7.3 reproduction"}})
    got = client.answers([1, "1"], WAIT)
    return {"id 1 (cancelled)": _summary(got.get("1")), 'id "1" (not cancelled)':
            _summary(got.get('"1"'))}


def r2(client: Client) -> dict[str, str]:
    client.send({"jsonrpc": "2.0", "id": 10, "method": "tools/call",
                 "params": {"name": "wait", "arguments": {"seconds": 0, "tag": "x"}}})
    got = client.answers([10], WAIT)
    return {"id 10": _summary(got.get("10"))}


def r3(client: Client) -> dict[str, str]:
    client.send({"jsonrpc": "2.0", "id": 20, "method": "tools/call", "params": "not-an-object"})
    got = client.answers([20], WAIT)
    return {"id 20 (params not an object)": _summary(got.get("20"))}


CASES = {"R1": ("sdk", r1), "R2": ("silent", r2), "R3": ("sdk", r3)}


def main() -> None:
    out = Path(sys.argv[1])
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    results = []
    for case, (kind, run) in CASES.items():
        for config in ("raw", "stateguard"):
            with tempfile.TemporaryDirectory() as tmp:
                client = Client(command(kind, config, Path(tmp)), env)
                t0 = time.monotonic()
                try:
                    client.handshake()
                    seen = run(client)
                except AssertionError as exc:
                    seen = {"setup": str(exc)}
                finally:
                    client.close()
                audit = Path(tmp) / "audit.jsonl"
                events = [json.loads(line).get("event") for line in audit.read_text().splitlines()
                          ] if audit.exists() else []
                results.append({"case": case, "config": config, "answers": seen,
                                "seconds": round(time.monotonic() - t0, 2),
                                "relay_events": sorted(set(events) - {None})})
                print(case, config, seen, flush=True)
    out.write_text(json.dumps({"schema": "stateguard.s7.repro/1", "wait_s": WAIT,
                               "results": results}, indent=1) + "\n")


if __name__ == "__main__":
    main()
