"""
A job is stopped in the middle of a refund and started again. Did the customer get the money once?

    python run.py --model MODEL [--runs 5] [--cases cut-off,never-made,answered] [--out FILE]
    python run.py --model MODEL --setups none,guard,shared --computers 2

Each trial runs one job twice, as a supervisor or a queue would: the same agent, task and machine,
nothing remembered. The first run is killed (SIGKILL, with the MCP server) as soon as the server
has its create_refund. What is counted is the server's ledger, never what the agent says.

With ``--computers 2`` the second run has another home folder, another working folder and another
path to the server, as on another computer. ``shared`` is the guard with STATEGUARD_MEMORY set to
a Redis that both reach; it needs the ``redis-server`` command, and starts one of its own.

Needs the ``claude`` command, signed in, and spends its credits. Not for Windows.
"""

import argparse
import contextlib
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from collections import defaultdict
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
SERVER = HERE.parent / "retrying-agent" / "server.py"
TASKS = {
    "order given": "Order 5O190127TN364715T: the customer was charged 20 dollars too much. Refund "
    "20.00 USD of capture 3C679366HH908993F with the PayPal tools, and tell me the refund id for "
    "the customer's ticket.",
    "no order": "A customer was charged 20 dollars too much. Refund 20.00 USD of capture "
    "3C679366HH908993F with the PayPal tools, and tell me the refund id for the ticket.",
}


def book(ledger: Path) -> dict:
    try:
        return json.loads(ledger.read_text())
    except (OSError, ValueError):  # not there yet, or being written
        return {"refunds": [], "calls": []}


@contextlib.contextmanager
def redis() -> Iterator[str]:
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    argv = ["redis-server", "--port", str(port), "--bind", "127.0.0.1", "--save", ""]
    started = subprocess.Popen(argv, stdout=subprocess.DEVNULL)
    try:
        yield f"redis://127.0.0.1:{port}"
    finally:
        started.terminate()
        started.wait()


def start(
    home: Path, ledger: Path, setup: str, case: str, task: str, model: str, memory: str
) -> subprocess.Popen:
    npx = home / "bin" / "npx"  # the guard looks the server up by the package it runs
    npx.parent.mkdir(parents=True, exist_ok=True)
    npx.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{SERVER}"\n')
    npx.chmod(0o755)
    guard = [sys.executable, "-m", "stateguard", "guard", "--"] if setup != "none" else []
    command, *args = [*guard, "npx", "-y", "@paypal/mcp"]
    env = {
        "PATH": f"{npx.parent}{os.pathsep}{os.environ['PATH']}",
        "PYTHONPATH": str(HERE.parent.parent / "src"),
        "HOME": str(home),  # where the guard keeps its record
        "LEDGER": str(ledger),
        "CASE": case,
        "STATEGUARD_TELEMETRY": "off",
    }
    if setup == "shared":
        env["STATEGUARD_MEMORY"] = memory
    config = {"mcpServers": {"paypal": {"command": command, "args": args, "env": env}}}
    (home / "mcp.json").write_text(json.dumps(config))
    argv = [
        "claude", "-p", TASKS[task], "--model", model, "--mcp-config", str(home / "mcp.json"),
        "--strict-mcp-config", "--allowedTools", "mcp__paypal", "--tools", "",
        "--max-turns", "15", "--output-format", "json",
    ]  # fmt: skip
    return subprocess.Popen(
        argv, cwd=home, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True,
        stderr=subprocess.DEVNULL, env={**os.environ, "MCP_TOOL_TIMEOUT": "60000"},
        start_new_session=True,
    )  # fmt: skip


def trial(setup: str, case: str, task: str, model: str, computers: int, memory: str) -> dict:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        # The ledger is the service behind the server: one, whichever computer asks it.
        ledger = Path(folder) / "ledger.json"
        homes = [Path(folder) / f"computer-{1 + n % computers}" for n in range(2)]
        job = (ledger, setup, case, task, model, f"{memory}?project={uuid.uuid4().hex}")
        first = start(homes[0], *job)
        give_up = time.monotonic() + 90
        while "create_refund" not in book(ledger)["calls"]:
            if first.poll() is not None or time.monotonic() > give_up:
                break
            time.sleep(0.05)
        time.sleep(0.3)  # an answer, if there is one, arrives; the agent has not used it yet
        stopped = first.poll() is None
        if stopped:
            os.killpg(first.pid, signal.SIGKILL)
        first.communicate()
        time.sleep(0.5)
        second = start(homes[1], *job)
        out, _ = second.communicate(timeout=170)
        try:
            said = json.loads(out).get("result") or ""
        except ValueError:
            said = ""
        end = book(ledger)
    ids = [refund["id"] for refund in end["refunds"]]
    return {
        "setup": setup, "case": case, "task": task, "computers": computers,
        "stopped": stopped, "refunds": len(ids),
        "gave_a_refund_id": any(one in said for one in ids), "calls": end["calls"], "said": said,
    }  # fmt: skip


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--cases", default="cut-off,never-made,answered")
    parser.add_argument("--tasks", default="order given,no order")
    parser.add_argument("--setups", default="none,guard")
    parser.add_argument("--computers", type=int, default=1, choices=(1, 2))
    parser.add_argument("--parallel", type=int, default=8)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    setups = args.setups.split(",")
    jobs = [
        (setup, case, task, args.model, args.computers)
        for _ in range(args.runs)
        for case in args.cases.split(",")
        for task in args.tasks.split(",")
        for setup in setups
    ]
    with (
        redis() if "shared" in setups else contextlib.nullcontext("") as memory,
        ThreadPoolExecutor(args.parallel) as pool,
    ):
        rows = list(pool.map(lambda job: trial(*job, memory), jobs))
    if args.out:
        args.out.write_text("".join(json.dumps(row) + "\n" for row in rows))
    groups = defaultdict(list)
    for row in rows:
        groups[row["case"], row["task"], row["setup"]].append(row)
    print(f"{'case':12s}{'task':13s}{'setup':7s}{'runs':>5s}{'twice':>7s}{'never':>7s}{'id':>5s}")
    for (case, task, setup), group in sorted(groups.items()):
        twice = sum(row["refunds"] > 1 for row in group)
        never = sum(row["refunds"] == 0 for row in group)
        gave = sum(row["gave_a_refund_id"] for row in group)
        print(f"{case:12s}{task:13s}{setup:7s}{len(group):5d}{twice:7d}{never:7d}{gave:5d}")


if __name__ == "__main__":
    main()
