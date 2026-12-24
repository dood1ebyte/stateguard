"""Kill the relay at a random moment around a refund, start a new one, ask again, count refunds.

    python benchmarks/relay-restart/run.py --trials 50 --seed 1 --out runs/seed1.jsonl
    python benchmarks/relay-restart/run.py --latency

Refunds are counted in the server's own database, never from what the client was told.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import signal
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
STEP = 0.02  # the server saves the refund one step after the call, and answers one step later
#: arm -> (the provider key is declared, the guard's calls are kept in a file)
ARMS = {
    "hold": (False, False),
    "hold+record": (False, True),
    "key": (True, False),
    "key+record": (True, True),
}


class Relay:
    def __init__(self, folder: Path, arm: str, delay: float) -> None:
        keyed, recorded = ARMS[arm]
        entry = {"name": "refund", "effect": "non_idempotent"}
        entry |= {"resend_key": "key"} if keyed else {"resend_ignore": ["key"]}
        (folder / "effects.json").write_text(json.dumps({"tools": [entry]}))
        command = [sys.executable, "-m", "stateguard", "relay", "stdio", "--retry", "auto",
                   "--hold-resends", "60", "--effects", str(folder / "effects.json"),
                   "--audit", str(folder / "audit.jsonl")]  # fmt: skip
        if recorded:
            command += ["--hold-record", str(folder / "hold.db")]
        command += ["--", sys.executable, str(HERE / "server.py"), str(folder / "refunds.db"),
                    str(delay)]  # fmt: skip
        self.process = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )  # fmt: skip
        client = {"name": "bench", "version": "1"}
        hello = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": client}
        self.request(1, "initialize", hello)
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.request(2, "tools/list", {})

    def send(self, message: dict) -> None:
        self.process.stdin.write(json.dumps(message).encode() + b"\n")
        self.process.stdin.flush()

    def request(self, ident: int, method: str, params: dict) -> dict:
        self.send({"jsonrpc": "2.0", "id": ident, "method": method, "params": params})
        for line in self.process.stdout:
            message = json.loads(line)
            if message.get("id") == ident:
                return message
        raise RuntimeError("the relay stopped")

    def kill(self, *, server_too: bool) -> None:
        if server_too:
            os.killpg(self.process.pid, signal.SIGKILL)
        else:
            self.process.kill()
        self.process.wait()

    def close(self) -> None:
        self.process.stdin.close()
        self.process.wait(timeout=20)


def refund(amount: int = 4999) -> dict:
    """The client makes a new key for every try."""
    arguments = {"order": "8812", "amount": amount, "key": uuid.uuid4().hex}
    return {"name": "refund", "arguments": arguments}


def trial(arm: str, number: int, kill_after: float, server_too: bool) -> dict:
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        first = Relay(folder, arm, STEP)
        first.send({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": refund()})
        time.sleep(kill_after)
        first.kill(server_too=server_too)
        time.sleep(3 * STEP)  # a server that outlives its relay finishes what it was doing
        db = sqlite3.connect(folder / "refunds.db")
        count = "SELECT count(*) FROM refunds"
        before = db.execute(count).fetchone()[0]
        second = Relay(folder, arm, STEP)
        reply = second.request(3, "tools/call", refund())
        second.close()
        after = db.execute(count).fetchone()[0]
        db.close()
        failed = "hold_record_failed" in (folder / "audit.jsonl").read_text()
    return {
        "arm": arm, "trial": number, "kill_after_ms": round(kill_after * 1000, 1),
        "killed": "relay and server" if server_too else "relay",
        "refunds_before_retry": before, "refunds": after,
        "retry": "held" if "error" in reply else "answered", "record_failed": failed,
    }  # fmt: skip


def latency(arm: str, calls: int = 300) -> list[float]:
    """Milliseconds per refund, each a different one, through a server that answers at once."""
    with tempfile.TemporaryDirectory() as name:
        relay = Relay(Path(name), arm, 0)
        took = []
        for number in range(calls):
            start = time.perf_counter()
            relay.request(10 + number, "tools/call", refund(number))
            took.append((time.perf_counter() - start) * 1000)
        relay.close()
    return took


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--trials", type=int, default=50, help="per arm")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--latency", action="store_true")
    args = parser.parse_args()
    if args.latency:
        for arm in ("hold", "hold+record", "hold", "hold+record"):
            took = sorted(latency(arm))
            print(f"{arm:12} median {statistics.median(took):.2f} ms   "
                  f"95th {took[int(len(took) * 0.95)]:.2f} ms")  # fmt: skip
        return
    rng = random.Random(args.seed)
    # The same moments for every arm, from "before the refund" to "after the answer".
    moments = [(rng.uniform(0, 3.5 * STEP), rng.random() < 0.5) for _ in range(args.trials)]
    work = [(arm, n, *moment) for n, moment in enumerate(moments) for arm in ARMS]
    with ThreadPoolExecutor(args.jobs) as pool:
        rows = list(pool.map(lambda item: trial(*item), work))
    if args.out:
        args.out.write_text("".join(json.dumps(row) + "\n" for row in rows))
    for arm in ARMS:
        mine = [row for row in rows if row["arm"] == arm]
        print(f"{arm:12} refunds {dict(sorted(Counter(r['refunds'] for r in mine).items()))}   "
              f"retry {dict(Counter(r['retry'] for r in mine))}   "
              f"record failures {sum(r['record_failed'] for r in mine)}")  # fmt: skip


if __name__ == "__main__":
    main()
