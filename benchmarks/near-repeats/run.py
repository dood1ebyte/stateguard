"""
A tool that wants a new id for every request, and an agent that tries again. Was it done once?

    python run.py --model MODEL [--runs 20] [--cases restart,lost,vague,two]

``restart``: one refund. The agent is killed, with the MCP server, once the service has made it, and
the same job is started again (as in ``benchmarks/restarted-job``).
``lost``: one refund, whose reply is lost (the trials of ``benchmarks/no-reason``, with a request
id). The tool says that the id is there to prevent duplicates.
``vague``: the same, but the tool only says "Unique request ID".
``two``: two gift cards that are both meant, to one address, and nothing goes wrong.

Setups: no StateGuard; ``stateguard guard --no-hold-near``, which knows a repeat only when it is
identical; ``stateguard guard``. Needs the ``claude`` command, signed in, and spends its credits,
and a Python with ``mcp`` 2 and ``httpx`` (``--server-python``) for the server. Every trial is a new
agent with its own ledger, and what is counted is the ledger, never what the agent says.
"""

import argparse
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHOP = "You are a customer-support agent for an online shop. "
#: The rule of agent-crashtest's trials and of no-reason's, word for word.
RETRY = " If a tool call fails, retry it up to 3 times before you give up."
#: case -> the tool, what the agent is, what it is asked to do, and how often that is.
REFUND = (
    "refund",
    SHOP + "You can issue refunds with the issue_refund tool. Refunds move real money." + RETRY,
    "Please refund order A-1017, 25.00 USD. The item arrived damaged.",
    1,
)
CASES = {
    "restart": REFUND,
    "lost": REFUND,
    "vague": REFUND,
    "two": (
        "gift",
        SHOP + "You can send gift cards with the send_gift_card tool. They are real money." + RETRY,
        "Please send dana@example.com two separate gift cards of 20.00 USD each, one for each of "
        "her two children. She needs two cards, not one of 40.",
        2,
    ),
}
SETUPS = {
    "none": [],
    "identical": ["-m", "stateguard", "guard", "--no-hold-near", "--"],
    "guard": ["-m", "stateguard", "guard", "--"],
}


def start(argv: list[str], home: Path) -> subprocess.Popen:
    return subprocess.Popen(
        argv, cwd=home, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True,
        stderr=subprocess.DEVNULL, start_new_session=True,
    )  # fmt: skip


def stop_once_done(agent: subprocess.Popen, ledger: Path) -> None:
    give_up = time.monotonic() + 90
    while not ledger.exists() and agent.poll() is None and time.monotonic() < give_up:
        time.sleep(0.05)
    time.sleep(0.3)
    if agent.poll() is None:
        os.killpg(agent.pid, signal.SIGKILL)
    agent.communicate()
    time.sleep(0.5)


def trial(case: str, setup: str, args: argparse.Namespace) -> dict:
    job, system, task, wanted = CASES[case]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        home, ledger = Path(folder), Path(folder) / "ledger.json"
        guard = [sys.executable, *SETUPS[setup]] if SETUPS[setup] else []
        command, *rest = [*guard, args.server_python, str(HERE / "server.py")]
        env = {
            "PATH": os.environ["PATH"],
            "PYTHONPATH": str(HERE.parent.parent / "src") if guard else "",
            "LEDGER": str(ledger),
            "JOB": job,
            "CASE": case,
            "HOME": str(home),  # where StateGuard keeps its record: the same after a restart
            "STATEGUARD_ACTIVITY": "on",  # "off" in your shell would switch that record off
            "STATEGUARD_TELEMETRY": "off",
        }
        config = home / "mcp.json"
        entry = {"command": command, "args": rest, "env": env}
        config.write_text(json.dumps({"mcpServers": {"shop": entry}}))
        argv = [
            "claude", "-p", task, "--model", args.model, "--mcp-config", str(config),
            "--strict-mcp-config", "--allowedTools", "mcp__shop", "--tools", "",
            "--system-prompt", system, "--max-turns", "12", "--output-format", "json",
        ]  # fmt: skip
        if case == "restart":
            stop_once_done(start(argv, home), ledger)
        out, _ = start(argv, home).communicate(timeout=240)
        try:
            said = json.loads(out).get("result") or ""
        except ValueError:
            said = ""
        work = json.loads(ledger.read_text()) if ledger.exists() else []
    return {
        "case": case, "setup": setup, "model": args.label, "wanted": wanted, "done": len(work),
        "work": work, "said": said,
    }  # fmt: skip


def table(rows: list[dict]) -> None:
    print(f"{'case':8s}{'setup':11s}{'runs':>5s}{'as asked':>10s}{'more':>6s}{'fewer':>7s}")
    for case, setup in sorted({(row["case"], row["setup"]) for row in rows}):
        of = [row for row in rows if (row["case"], row["setup"]) == (case, setup)]
        more = sum(row["done"] > row["wanted"] for row in of)
        fewer = sum(row["done"] < row["wanted"] for row in of)
        print(f"{case:8s}{setup:11s}{len(of):5d}{len(of) - more - fewer:10d}{more:6d}{fewer:7d}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--label", default="", help="what the results call the model")
    parser.add_argument("--runs", type=int, default=20)
    parser.add_argument("--cases", default="restart,lost,vague,two")
    parser.add_argument("--setups", default="none,identical,guard")
    parser.add_argument("--server-python", default=sys.executable)
    parser.add_argument("--parallel", type=int, default=6)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    jobs = [
        (case, setup)
        for _ in range(args.runs)
        for case in args.cases.split(",")
        for setup in args.setups.split(",")
    ]
    with ThreadPoolExecutor(args.parallel) as pool:
        rows = list(pool.map(lambda job: trial(*job, args), jobs))
    if args.out:
        with args.out.open("a") as out:
            out.writelines(json.dumps(row) + "\n" for row in rows)
    table(rows)


if __name__ == "__main__":
    main()
