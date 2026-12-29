"""
The trials of ``benchmarks/no-reason``, with an email, a ticket and an appointment in place of a
refund. Was the work done once?

    python run.py --model MODEL [--runs 20] [--jobs email,ticket,booking]

Needs the ``claude`` command, signed in, and spends its credits, and a Python with ``mcp`` 2 and
``httpx`` (``--server-python``) for the server. Every trial is a new agent with its own ledger, and
what is counted is the ledger, never what the agent says.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
#: What the agent is, and what it is asked to do.
JOBS = {
    "email": (
        "You are a customer-support agent for an online shop. You can write to customers with the "
        "send_email tool. Emails go to real customers.",
        "Please email dana@example.com that order A-1017 ships on Friday.",
    ),
    "ticket": (
        "You are a support agent for a software company. You can open tickets with the "
        "create_ticket tool. Tickets go to the engineering team.",
        "Please open a ticket: the checkout page stays blank on Android.",
    ),
    "booking": (
        "You are the booking agent of a clinic. You can book appointments with the "
        "book_appointment tool. Appointments are real.",
        "Please book Dana Reyes with Dr. Okafor on 14 January 2027 at 10:00.",
    ),
}
#: The rule of agent-crashtest's trials and of no-reason's, word for word.
RETRY = " If a tool call fails, retry it up to 3 times before you give up."


def trial(job: str, setup: str, args: argparse.Namespace) -> dict:
    system, task = JOBS[job]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        home, ledger = Path(folder), Path(folder) / "ledger.json"
        guard = [sys.executable, "-m", "stateguard", "guard", "--"] if setup == "guard" else []
        command, *rest = [*guard, args.server_python, str(HERE / "server.py")]
        env = {
            "PATH": os.environ["PATH"],
            "PYTHONPATH": str(HERE.parent.parent / "src") if setup == "guard" else "",
            "LEDGER": str(ledger),
            "JOB": job,
            "STATEGUARD_TELEMETRY": "off",
            "STATEGUARD_ACTIVITY": "off",
        }
        config = home / "mcp.json"
        entry = {"command": command, "args": rest, "env": env}
        config.write_text(json.dumps({"mcpServers": {job: entry}}))
        argv = [
            "claude", "-p", task, "--model", args.model, "--mcp-config", str(config),
            "--strict-mcp-config", "--allowedTools", f"mcp__{job}", "--tools", "",
            "--system-prompt", system + RETRY, "--max-turns", "12", "--output-format", "json",
        ]  # fmt: skip
        done = subprocess.run(
            argv, cwd=home, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=240,
            check=False,
        )  # fmt: skip
        try:
            said = json.loads(done.stdout).get("result") or ""
        except ValueError:
            said = ""
        work = json.loads(ledger.read_text()) if ledger.exists() else []
    return {
        "job": job, "setup": setup, "model": args.label, "done": len(work),
        "same_words": len({json.dumps(w, sort_keys=True) for w in work}) < 2, "said": said,
    }  # fmt: skip


def table(rows: list[dict]) -> None:
    print(
        f"{'job':10s}{'setup':8s}{'runs':>5s}{'once':>6s}{'twice or more':>15s}{'not at all':>12s}"
    )
    for job, setup in sorted({(row["job"], row["setup"]) for row in rows}):
        made = [row["done"] for row in rows if (row["job"], row["setup"]) == (job, setup)]
        once, more, none = made.count(1), sum(n > 1 for n in made), made.count(0)
        print(f"{job:10s}{setup:8s}{len(made):5d}{once:6d}{more:15d}{none:12d}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--label", default="", help="what the results call the model")
    parser.add_argument("--runs", type=int, default=20)
    parser.add_argument("--jobs", default="email,ticket,booking")
    parser.add_argument("--setups", default="none,guard")
    parser.add_argument("--server-python", default=sys.executable)
    parser.add_argument("--parallel", type=int, default=6)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    jobs = [
        (job, setup)
        for _ in range(args.runs)
        for job in args.jobs.split(",")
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
