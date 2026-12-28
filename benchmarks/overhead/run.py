"""What does StateGuard add to a call? See README.md.

python run.py                    # 20 seconds
python run.py --long 20000       # and what a session is like after 20,000 different writes
"""

from __future__ import annotations

import argparse
import http.client
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, cast

HERE = Path(__file__).resolve().parent
SERVER = [sys.executable, str(HERE / "server.py")]
VERSION = "2025-06-18"
KINDS: dict[str, tuple[str, dict[str, int]]] = {
    "read": ("list_items", {}),
    "read, 200 KB answer": ("list_items", {"size": 200_000}),
    "write": ("create_item", {}),
}

AT_ONCE = {
    "list_items": "50 reads at once, 100 ms each",
    "create_item": "50 writes at once, 100 ms each",
}


class Client:
    """The smallest MCP client, so that it adds as little as possible itself."""

    def __init__(self, command: list[str], env: dict[str, str]) -> None:
        started = time.perf_counter()
        self.process = subprocess.Popen(
            command, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0
        )
        assert self.process.stdout is not None
        self.answers = io.BufferedReader(cast(io.FileIO, self.process.stdout), 1 << 16)
        self.last = 0
        info = {"name": "overhead", "version": "1"}
        params = {"protocolVersion": VERSION, "capabilities": {}, "clientInfo": info}
        self.ask("initialize", params)
        self.start = time.perf_counter() - started
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.ask("tools/list", {})

    def send(self, message: dict[str, Any]) -> None:
        assert self.process.stdin is not None
        self.process.stdin.write(json.dumps(message).encode() + b"\n")

    def ask(self, method: str, params: dict[str, Any]) -> float:
        self.last += 1
        started = time.perf_counter()
        self.send({"jsonrpc": "2.0", "id": self.last, "method": method, "params": params})
        while True:
            line = self.answers.readline()
            if not line:
                raise SystemExit(f"no answer to {method}: the process ended")
            if f'"id": {self.last},'.encode() in line or f'"id":{self.last},'.encode() in line:
                took = time.perf_counter() - started
                break
        answer = json.loads(line)
        if "error" in answer or answer["result"].get("isError"):
            raise SystemExit(f"{method} failed: {line[:300]!r}")
        return took

    def at_once(self, tool: str, many: int, wait: float) -> float:
        """Until all of *many* calls are answered, each of which takes *wait* seconds."""
        first, self.last = self.last + 1, self.last + many
        missing = set(range(first, self.last + 1))
        started = time.perf_counter()
        for number in range(first, self.last + 1):
            params = {"name": tool, "arguments": {"n": -number, "wait": wait}}
            self.send({"jsonrpc": "2.0", "id": number, "method": "tools/call", "params": params})
        while missing:
            answer = json.loads(self.answers.readline())
            if answer.get("id") in missing:
                assert not answer["result"]["isError"], answer
                missing.remove(answer["id"])
        return time.perf_counter() - started

    def memory(self) -> float | None:
        """In MB, on Linux: what the process itself uses, without the server it started."""
        status = Path(f"/proc/{self.process.pid}/status")
        if not status.exists():
            return None
        fields = dict(line.split(":", 1) for line in status.read_text().splitlines())
        return int(fields["VmRSS"].split()[0]) / 1024

    def close(self) -> None:
        assert self.process.stdin is not None
        self.process.stdin.close()
        self.process.wait(20)
        self.answers.close()


class Direct:
    """A client that talks to a URL itself, over one connection that stays open."""

    def __init__(self, port: int) -> None:
        self.connection = http.client.HTTPConnection("127.0.0.1", port)
        self.last = 0

    def ask(self, method: str, params: dict[str, Any]) -> float:
        self.last += 1
        started = time.perf_counter()
        message = {"jsonrpc": "2.0", "id": self.last, "method": method, "params": params}
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        self.connection.request("POST", "/mcp", json.dumps(message), headers)
        answer = self.connection.getresponse().read()
        took = time.perf_counter() - started
        assert b'"isError": false' in answer
        return took

    def close(self) -> None:
        self.connection.close()


def at(times: list[float], share: float) -> float:
    return sorted(times)[min(len(times) - 1, int(len(times) * share))] * 1000


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--calls", type=int, default=200, help="of each kind, in each round")
    parser.add_argument("--stateguard", default=shutil.which("stateguard") or "stateguard")
    parser.add_argument("--long", type=int, default=0, metavar="CALLS")
    parser.add_argument("--out", type=Path)
    asked = parser.parse_args()

    calls: dict[tuple[str, str], list[float]] = defaultdict(list)
    starts: dict[str, list[float]] = defaultdict(list)
    memory: list[float] = []
    number = 0

    def measure(arm: str, client: Client | Direct, kinds: dict[str, str]) -> None:
        nonlocal number
        for kind, label in kinds.items():
            tool, arguments = KINDS[kind]
            for _ in range(asked.calls):
                number += 1
                params = {"name": tool, "arguments": {**arguments, "n": number}}
                calls[arm, label].append(client.ask("tools/call", params))
        if isinstance(client, Client) and kinds is here:
            for tool, label in AT_ONCE.items():
                calls[arm, label].append(client.at_once(tool, 50, 0.1))
        client.close()

    guard = [asked.stateguard, "guard", "--"]
    here = {kind: kind for kind in KINDS}
    there = {kind: f"{kind}, server at a URL" for kind in ("read", "write")}
    with tempfile.TemporaryDirectory() as home:
        env = {**os.environ, "STATEGUARD_TELEMETRY": "off", "HOME": home, "USERPROFILE": home}
        web = subprocess.Popen([*SERVER, "http"], stdout=subprocess.PIPE, text=True)
        assert web.stdout is not None
        port = int(web.stdout.readline())
        try:
            for _ in range(asked.rounds):
                client = Client(SERVER, env)
                starts["direct"].append(client.start)
                measure("direct", client, here)
                client = Client([*guard, *SERVER], env)
                starts["StateGuard"].append(client.start)
                memory += [used] if (used := client.memory()) else []
                measure("StateGuard", client, here)
                measure("direct", Direct(port), there)
                measure("StateGuard", Client([*guard, f"http://127.0.0.1:{port}/mcp"], env), there)
        finally:
            web.terminate()
            web.wait()
        if asked.long:
            client = Client([*guard, *SERVER], env)
            for part in range(1, 5):
                label = f"write, part {part} of a long session"
                for _ in range(asked.long // 4):
                    number += 1
                    params = {"name": "create_item", "arguments": {"n": number}}
                    calls["StateGuard", label].append(client.ask("tools/call", params))
                used = client.memory()
                size = "" if used is None else f", {used:.0f} MB"
                half = at(calls["StateGuard", label], 0.5)
                print(f"after {part * asked.long // 4} writes: {half:.1f} ms a write{size}")
            client.close()
            print()

    print("| | | direct | with StateGuard | added |\n|---|---|---|---|---|")
    for label in [*here.values(), *there.values()]:
        for name, share in (("half take less than", 0.5), ("99 of 100 take less than", 0.99)):
            direct, guarded = (at(calls[arm, label], share) for arm in ("direct", "StateGuard"))
            added = f"{guarded - direct:.1f} ms"
            print(f"| {label} | {name} | {direct:.1f} ms | {guarded:.1f} ms | {added} |")
    for label in AT_ONCE.values():
        direct, guarded = (at(calls[arm, label], 0.5) for arm in ("direct", "StateGuard"))
        print(f"| {label} | all take | {direct:.0f} ms | {guarded:.0f} ms | ", end="")
        print(f"{guarded - direct:.0f} ms |")
    direct, guarded = (at(starts[arm], 0.5) for arm in ("direct", "StateGuard"))
    print(f"| start | half take less than | {direct:.0f} ms | {guarded:.0f} ms | ", end="")
    print(f"{guarded - direct:.0f} ms |")
    if memory:
        print(f"| memory | | | {sum(memory) / len(memory):.0f} MB | |")
    if asked.out:
        with asked.out.open("w", encoding="utf-8") as file:
            for (arm, kind), times in calls.items():
                row = {"arm": arm, "kind": kind, "ms": [round(t * 1000, 3) for t in times]}
                file.write(json.dumps(row) + "\n")
            for arm, times in starts.items():
                row = {"arm": arm, "kind": "start", "ms": [round(t * 1000, 3) for t in times]}
                file.write(json.dumps(row) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
