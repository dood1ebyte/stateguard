"""oncecall's fault proxy between the guard and the server, and a client that retries blindly.

    ONCECALL=<venv>/bin/oncecall SG_STATEGUARD=<stateguard> python upstream_faults.py --out runs

client -> guard -> fault proxy (fault on the first tools/call) -> practice payments server.
Payments are counted in the server's own record after any late delivery has landed.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
from typing import Any

from run import (
    HERE,
    MODES,
    ONCECALL,
    STATEGUARD,
    effects,
    free_port,
    proxy_config,
    relay_events,
    serve,
)

PYTHON = str(Path(ONCECALL).with_name("python"))
ARMS = ("direct", "relay", "hold", "hold-tool-error", "keyed", "oncecall-proxy")
#: fault -> (seconds the answer or the request is held, the client's timeout)
FAULTS = {
    "none": (0.0, 5.0),
    "lost_response": (0.0, 5.0),
    "timeout_after_commit": (6.0, 2.0),
    "error_after_commit": (0.0, 5.0),
    "late_commit": (3.0, 5.0),
}


#: A patient client: it waits longer than any fault or guard here takes, and between tries.
PATIENT = (25.0, 5.0)


def trial(arm: str, mode: str, fault: str, number: int, out: Path, patient: bool) -> dict[str, Any]:
    name = f"upstream-{fault}-{mode}-{arm}-{number}"
    work = Path(tempfile.mkdtemp(prefix=name + "-"))
    truth, audit = work / "truth.jsonl", out / f"{name}.audit.jsonl"
    (work / "effects.json").write_text(effects("payments", arm == "keyed"))
    (work / "proxy.toml").write_text(proxy_config("payments", mode, work))
    world, faulty, port = free_port(), free_port(), free_port()
    delay, timeout = FAULTS[fault]
    timeout, pause = PATIENT if patient else (timeout, 0.0)
    procs = []
    try:
        procs.append(serve([ONCECALL, "world", "--service", "payments", "--mode", mode, "--truth",
                            str(truth), "--transport", "http", "--port", str(world)],
                           world, work / "world.log"))  # fmt: skip
        procs.append(serve([PYTHON, "-m", "oncecall.faults.http_proxy", "--upstream",
                            f"http://127.0.0.1:{world}", "--port", str(faulty), "--fault", fault,
                            "--delay", str(delay), "--log", str(work / "calls.jsonl")],
                           faulty, work / "faults.log"))  # fmt: skip
        url = f"http://127.0.0.1:{faulty}/mcp"
        if arm == "oncecall-proxy":
            procs.append(serve([ONCECALL, "proxy", "--config", str(work / "proxy.toml"),
                                "--upstream-url", url, "--transport", "http", "--port", str(port)],
                               port, work / "proxy.log"))  # fmt: skip
        elif arm != "direct":
            guard = [] if arm == "relay" else ["--hold-resends", "60"]
            if arm == "hold-tool-error":
                guard += ["--held-as", "tool-error"]
            procs.append(serve([STATEGUARD, "relay", "http", "--listen", f"127.0.0.1:{port}",
                                "--retry", "auto", "--effects", str(work / "effects.json"), *guard,
                                "--audit", str(audit), "--", url],
                               port, work / "relay.log"))  # fmt: skip
        front = url if arm == "direct" else f"http://127.0.0.1:{port}/mcp"
        started = time.monotonic()
        done = subprocess.run([PYTHON, str(HERE / "retry_client.py"), front, f"inv-{number}",
                               str(timeout), str(pause)], capture_output=True, text=True,
                              timeout=120, check=False)  # fmt: skip
        elapsed = time.monotonic() - started
        time.sleep(max(0.0, delay + 2 - elapsed) + 0.5)  # a held delivery has landed by now
    finally:
        for proc in reversed(procs):
            proc.terminate()
            proc.wait(10)
    # The fault proxy writes its log on the first request; no log means that nothing arrived.
    calls = [json.loads(x) for x in (work / "calls.jsonl").read_text().splitlines()]
    client = json.loads(done.stdout) if done.stdout else {"error": done.stderr[-600:]}
    return {
        "arm": arm, "mode": mode, "fault": fault, "trial": number,
        "patient_client": patient,
        "payments": len(truth.read_text().splitlines()),
        "calls_reaching_the_fault_proxy": sum(c["tool"] == "pay_invoice" for c in calls),
        "fault_applied": sum(bool(c["fault"]) for c in calls), "seconds": round(elapsed, 1),
        "relay_events": relay_events(audit), "client": client,
    }  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--trials", type=int, default=5)
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--only", default="")
    ap.add_argument("--patient", action="store_true", help="a client that waits (PATIENT)")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    cells = [
        (arm, mode, fault, n)
        for fault, mode, arm, n in product(FAULTS, MODES, ARMS, range(1, args.trials + 1))
        if args.only in f"{fault}-{mode}-{arm}"
    ]
    with ThreadPoolExecutor(args.jobs) as pool:
        rows = list(pool.map(lambda c: trial(*c, args.out, args.patient), cells))
    name = "upstream-faults-patient.json" if args.patient else "upstream-faults.json"
    (args.out / name).write_text(json.dumps(rows, indent=1) + "\n")
    table = Counter(
        (r["fault"], r["mode"], r["arm"], r["payments"], r["client"].get("said")) for r in rows
    )
    for (fault, mode, arm, paid, said), n in sorted(table.items()):
        print(f"{fault:<22}{mode:<13}{arm:<16}payments={paid} client says {said}: {n}")


if __name__ == "__main__":
    sys.exit(main())
