"""One lost moment, one refund? Razorpay's own MCP server, in Razorpay's free test mode.

    export RAZORPAY_KEY_ID=rzp_test_... RAZORPAY_KEY_SECRET=...
    python run.py --payment pay_... [--trials 10] [--server "docker run --rm -i ... razorpay/mcp"]

Needs `stateguard` (pip install sguard) and Docker, and a captured test payment (README.md). It
refuses keys that are not test keys. Every trial asks for one refund of the smallest amount, with
a note that marks the trial, and then does what goes wrong in real life:

- restarted: the refund is made, the job is killed and started again, and asks for it again.
- impatient: the client gives up on the answer after a moment and asks again.

The refunds are then counted at Razorpay, by that note. No model is involved: the second call is the
one an agent makes when nothing stops it (benchmarks/restarted-job has real agents).
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any

DOCKER = "docker run --rm -i -e RAZORPAY_KEY_ID -e RAZORPAY_KEY_SECRET razorpay/mcp"
ARMS = ("without", "guard")
SCENARIOS = ("restarted", "impatient")
WAIT = 60.0


class Client:
    """One MCP session with a server over stdio, no SDK."""

    def __init__(self, command: list[str]) -> None:
        self.proc = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            start_new_session=True,
            env={**os.environ, "STATEGUARD_TELEMETRY": "off", "STATEGUARD_ACTIVITY": "off"},
        )
        self.answers: queue.Queue[dict[str, Any] | None] = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        self.last = 0
        who = {"name": "refund-trial", "version": "1"}
        hello = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": who}
        self.wait(self.send("initialize", hello))
        self._write({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _read(self) -> None:
        assert self.proc.stdout is not None
        for line in self.proc.stdout:
            try:
                self.answers.put(json.loads(line))
            except ValueError:
                continue
        self.answers.put(None)

    def _write(self, message: dict[str, Any]) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()

    def send(self, method: str, params: dict[str, Any]) -> int:
        self.last += 1
        self._write({"jsonrpc": "2.0", "id": self.last, "method": method, "params": params})
        return self.last

    def wait(self, *idents: int) -> dict[int, dict[str, Any]]:
        """The answers to these requests, whatever their order."""
        got: dict[int, dict[str, Any]] = {}
        until = time.monotonic() + WAIT
        while len(got) < len(idents):
            message = self.answers.get(timeout=max(0.01, until - time.monotonic()))
            if message is None:
                sys.exit("the server ended: does its command work in a terminal?")
            if message.get("id") in idents and "method" not in message:
                got[message["id"]] = message
        return got

    def call(self, tool: str, arguments: dict[str, Any]) -> str:
        ident = self.send("tools/call", {"name": tool, "arguments": arguments})
        return said(self.wait(ident)[ident])

    def kill(self) -> None:
        """As a deploy, a time limit or a closed laptop does it."""
        if os.name == "nt":
            self.proc.kill()
        else:
            os.killpg(self.proc.pid, signal.SIGKILL)
        self.proc.wait()

    def close(self) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.close()
        try:
            self.proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            self.kill()


def said(answer: dict[str, Any]) -> str:
    if "error" in answer:
        return str(answer["error"].get("message"))
    return " ".join(part.get("text", "") for part in answer["result"].get("content", []))


def refunds(server: list[str], payment: str) -> list[dict[str, Any]]:
    """Every refund of the payment, as Razorpay lists them."""
    client = Client(server)
    found: list[dict[str, Any]] = []
    while True:
        page = {"payment_id": payment, "count": 100, "skip": len(found)}
        text = client.call("fetch_multiple_refunds_for_payment", page)
        try:
            items = json.loads(text)["items"]
        except (ValueError, KeyError, TypeError):
            sys.exit(f"could not list the refunds of {payment}: {text[:300]}")
        found += items
        if len(items) < 100:
            client.close()
            return found


def trial(command: list[str], scenario: str, arguments: dict[str, Any], patience: float) -> str:
    """Ask for the refund, lose the thread, ask again. What the second call was told."""
    client = Client(command)
    if scenario == "restarted":
        client.call("create_refund", arguments)
        client.kill()
        client = Client(command)
        answer = client.call("create_refund", arguments)
    else:
        call = {"name": "create_refund", "arguments": arguments}
        first = client.send("tools/call", call)
        time.sleep(patience)
        second = client.send("tools/call", call)
        answer = said(client.wait(first, second)[second])
    client.close()
    return answer


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--payment", required=True, help="a captured test payment, pay_...")
    parser.add_argument("--trials", type=int, default=10, help="of each scenario, on each side")
    parser.add_argument("--amount", type=int, default=100, help="of one refund, in paise")
    parser.add_argument("--patience", type=float, default=0.2, help="seconds, for 'impatient'")
    parser.add_argument("--server", default=DOCKER, help="the command that starts the server")
    parser.add_argument("--out", type=Path, default=Path("results.jsonl"))
    args = parser.parse_args()
    if not os.environ.get("RAZORPAY_KEY_ID", "").startswith("rzp_test_"):
        sys.exit("RAZORPAY_KEY_ID is not a test key (rzp_test_...). This makes refunds: test only.")
    if shutil.which("stateguard") is None:
        sys.exit("stateguard is not installed: pip install sguard")
    server = shlex.split(args.server)
    before = len(refunds(server, args.payment))
    print(f"{args.payment} has {before} refunds. Up to {args.trials * 8} more will be made.")
    rows = []
    with tempfile.TemporaryDirectory() as folder:
        guard = ["stateguard", "guard", "--hold-record", str(Path(folder) / "calls"), "--"]
        for number in range(args.trials):
            for scenario in SCENARIOS:
                for arm in ARMS:
                    mark = uuid.uuid4().hex
                    call = {"payment_id": args.payment, "amount": args.amount,
                            "notes": {"trial": mark}}  # fmt: skip
                    command = guard + server if arm == "guard" else server
                    told = trial(command, scenario, call, args.patience)
                    rows.append({"trial": number, "scenario": scenario, "arm": arm, "mark": mark,
                                 "told": told[:400]})  # fmt: skip
                    print(".", end="", flush=True)
    print()
    made = refunds(server, args.payment)
    for row in rows:
        notes = [refund.get("notes") or {} for refund in made]
        row["refunds"] = sum(note.get("trial") == row["mark"] for note in notes)
    args.out.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    print(f"{'':32}  trials  never  once  twice")
    for scenario in SCENARIOS:
        for arm in ARMS:
            counts = [r["refunds"] for r in rows if (r["scenario"], r["arm"]) == (scenario, arm)]
            never, once, twice = counts.count(0), counts.count(1), sum(c > 1 for c in counts)
            label = f"{scenario}, {'with StateGuard' if arm == 'guard' else 'without'}"
            print(f"{label:32}  {len(counts):6}  {never:5}  {once:4}  {twice:5}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
