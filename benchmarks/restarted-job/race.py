"""
Eight processes race for the same 400 calls on one shared memory. Is every call sent once?

    python race.py [--rounds 2] [--cuts 20] [--kills 3]

``--cuts``: how often a second every connection to the Redis is cut. ``--kills``: how many processes
are killed at a random moment in each round (SIGKILL); another one starts in their place. It needs
the ``redis-server`` and ``redis-cli`` commands and starts a Redis of its own. No model, no cost.
"""

import argparse
import contextlib
import random
import signal
import socket
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from stateguard.adapters.mcp.shared_record import SharedRecord, SharedRecordError

CALLS, WORKERS = 400, 8


def work(port: str, log: str, seed: str) -> None:
    """Send every call that nobody has sent, in an order of its own."""
    rng = random.Random(seed)
    record = SharedRecord(f"redis://127.0.0.1:{port}", 120, server="race")
    with open(log, "a", buffering=1) as out:
        for n in rng.sample(range(CALLS), CALLS):
            try:
                with record.transaction(f"call {n}"):
                    if record.earlier(f"call {n}", window=3600) is not None:
                        continue
                    row = record.add(f"call {n}", "tool", n)
                record.watch(row)
                out.write(f"sent {n}\n")
                time.sleep(rng.random() / 200)
                record.ended(row, "answered")
            except SharedRecordError:
                out.write("error\n")
    record.close()


def race(cuts: float, kills: int) -> Counter:
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = str(free.getsockname()[1])
    counts: Counter = Counter()
    with tempfile.TemporaryDirectory() as folder:
        log = Path(folder) / "log"
        log.touch()
        redis = subprocess.Popen(
            ["redis-server", "--port", port, "--save", "", "--dir", folder],
            stdout=subprocess.DEVNULL,
        )
        while True:
            with contextlib.suppress(OSError):
                socket.create_connection(("127.0.0.1", int(port)), 1).close()
                break

        def start(seed: int) -> subprocess.Popen:
            return subprocess.Popen(
                [sys.executable, __file__, "--worker", port, str(log), str(seed)]
            )

        running = [start(n) for n in range(WORKERS)]
        while alive := [one for one in running if one.poll() is None]:
            if cuts:
                cut = ["redis-cli", "-p", port, "CLIENT", "KILL", "TYPE", "normal"]
                subprocess.run(cut, capture_output=True, check=False)
                counts["times cut"] += 1
            if counts["killed"] < kills and random.random() < 0.3:
                random.choice(alive).send_signal(signal.SIGKILL)
                counts["killed"] += 1
                running.append(start(len(running)))
            time.sleep(1 / (cuts or 20))
        redis.terminate()
        redis.wait()
        lines = Counter(log.read_text().split("\n"))
    sent = [lines[f"sent {n}"] for n in range(CALLS)]
    counts.update({"once": sent.count(1), "never": sent.count(0), "errors": lines["error"]})
    counts["more than once"] = CALLS - counts["once"] - counts["never"]
    return counts


def main() -> None:
    if sys.argv[1:2] == ["--worker"]:
        work(*sys.argv[2:])
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--cuts", type=float, default=20)
    parser.add_argument("--kills", type=int, default=3)
    args = parser.parse_args()
    total: Counter = Counter()
    for _ in range(args.rounds):
        total.update(race(args.cuts, args.kills))
    for name in ("once", "more than once", "never", "errors", "times cut", "killed"):
        print(f"{name:15s}{total[name]:6d}")


if __name__ == "__main__":
    main()
