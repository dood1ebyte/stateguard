"""
A job is stopped in the middle of a refund and started again. Did the customer get the money once?

    python run.py --model MODEL [--runs 5] [--cases cut-off,never-made,answered] [--out FILE]

Each trial runs one job twice, as a supervisor or a queue would: the same agent, task and machine,
nothing remembered. The first run is killed (SIGKILL, with the MCP server) as soon as the server
has its create_refund. What is counted is the server's ledger, never what the agent says.

Needs the ``claude`` command, signed in, and spends its credits. Not for Windows.
"""

import argparse
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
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


def start(home: Path, setup: str, case: str, task: str, model: str) -> subprocess.Popen:
    npx = home / "bin" / "npx"  # the guard looks the server up by the package it runs
    npx.parent.mkdir(exist_ok=True)
    npx.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{SERVER}"\n')
    npx.chmod(0o755)
    guard = [sys.executable, "-m", "stateguard", "guard", "--"] if setup == "guard" else []
    command, *args = [*guard, "npx", "-y", "@paypal/mcp"]
    env = {
        "PATH": f"{npx.parent}{os.pathsep}{os.environ['PATH']}",
        "PYTHONPATH": str(HERE.parent.parent / "src"),
        "HOME": str(home),  # where the guard keeps its record: the same for both runs
        "LEDGER": str(home / "ledger.json"),
        "CASE": case,
        "STATEGUARD_TELEMETRY": "off",
    }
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


def trial(setup: str, case: str, task: str, model: str) -> dict:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        home = Path(folder)
        ledger = home / "ledger.json"
        first = start(home, setup, case, task, model)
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
        second = start(home, setup, case, task, model)
        out, _ = second.communicate(timeout=170)
        try:
            said = json.loads(out).get("result") or ""
        except ValueError:
            said = ""
        end = book(ledger)
    ids = [refund["id"] for refund in end["refunds"]]
    return {
        "setup": setup, "case": case, "task": task, "stopped": stopped, "refunds": len(ids),
        "gave_a_refund_id": any(one in said for one in ids), "calls": end["calls"], "said": said,
    }  # fmt: skip


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--cases", default="cut-off,never-made,answered")
    parser.add_argument("--tasks", default="order given,no order")
    parser.add_argument("--setups", default="none,guard")
    parser.add_argument("--parallel", type=int, default=8)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    jobs = [
        (setup, case, task, args.model)
        for _ in range(args.runs)
        for case in args.cases.split(",")
        for task in args.tasks.split(",")
        for setup in args.setups.split(",")
    ]
    with ThreadPoolExecutor(args.parallel) as pool:
        rows = list(pool.map(lambda job: trial(*job), jobs))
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
