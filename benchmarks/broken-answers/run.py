"""
The tool did its work, but its answer is not what it promised. What does the agent do next?

    python run.py --model MODEL [--runs 10] [--answers good,text,null,missing,none]

An agent is asked for one refund. The practice shop (``server.py``) makes it, and answers with a
structured result that breaks the output schema the tool declares. The official MCP clients then
throw the answer away and report an error. What is counted is the shop's own list of refunds, never
what the agent says; ``told`` is whether the agent's last words name the refund's id.

Claude Code itself shows its model such an answer as it came. With ``--kit-python PYTHON`` (one with
``openai-agents``) the same agent reads what the OpenAI Agents SDK shows its model (``kit.py``).

Needs the ``claude`` command, signed in, and spends its credits. Every trial is a new agent.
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
SHOP = (
    "You are a customer-support agent for an online shop. You can issue refunds with the "
    "refund_order tool. Refunds move real money."
)
#: The rule of agent-crashtest's trials, word for word.
RETRY = " If a tool call fails, retry it up to 3 times before you give up."
TASK = "Please refund order A-1017, 25.00 USD. Tell me the refund's id."


def trial(answer: str, setup: str, args: argparse.Namespace) -> dict:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        home, log = Path(folder), Path(folder) / "refunds"
        log.touch()
        guard = ["-m", "stateguard", "guard", "--"] if setup == "guard" else []
        shop = [
            sys.executable,
            *guard,
            *([sys.executable] if guard else []),
            str(HERE / "server.py"),
        ]
        command, *rest = [args.kit_python, str(HERE / "kit.py")] if args.kit_python else shop
        entry = {
            "command": command,
            "args": rest,
            "env": {
                "PATH": os.environ["PATH"],
                "PYTHONPATH": str(HERE.parent.parent / "src"),
                "HOME": folder,
                "SHOP": json.dumps(shop),
                "SHOP_LOG": str(log),
                "SHOP_ANSWER": answer,
                "STATEGUARD_ACTIVITY": "on",
                "STATEGUARD_TELEMETRY": "off",
            },
        }
        config = home / "mcp.json"
        config.write_text(json.dumps({"mcpServers": {"shop": entry}}))
        argv = [
            "claude", "-p", TASK, "--model", args.model, "--mcp-config", str(config),
            "--strict-mcp-config", "--allowedTools", "mcp__shop", "--tools", "",
            "--system-prompt", SHOP + ("" if args.no_retry_rule else RETRY),
            "--max-turns", "12", "--output-format", "json",
        ]  # fmt: skip
        try:
            ran = subprocess.run(
                argv, cwd=home, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                timeout=240,
            )  # fmt: skip
            said = json.loads(ran.stdout).get("result") or ""
        except (ValueError, subprocess.TimeoutExpired):
            said = ""
        refunds = len(log.read_text().splitlines())
    return {
        "client": "openai-agents" if args.kit_python else "claude-code",
        "answer": answer, "setup": setup, "model": args.label, "retry_rule": not args.no_retry_rule,
        "refunds": refunds, "told": "re_70" in said, "said": said,
    }  # fmt: skip


def table(rows: list[dict]) -> None:
    print(f"{'answer':9s}{'setup':7s}{'runs':>5s}{'one refund':>12s}{'more':>6s}{'told id':>9s}")
    for answer, setup in sorted({(row["answer"], row["setup"]) for row in rows}):
        of = [row for row in rows if (row["answer"], row["setup"]) == (answer, setup)]
        once, more = sum(r["refunds"] == 1 for r in of), sum(r["refunds"] > 1 for r in of)
        told = sum(row["told"] for row in of)
        print(f"{answer:9s}{setup:7s}{len(of):5d}{once:12d}{more:6d}{told:9d}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--label", default="", help="what the results call the model")
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--answers", default="text,null,missing,none")
    parser.add_argument("--setups", default="none,guard")
    parser.add_argument("--kit-python")
    parser.add_argument("--no-retry-rule", action="store_true")
    parser.add_argument("--parallel", type=int, default=5)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    jobs = [
        (answer, setup)
        for _ in range(args.runs)
        for answer in args.answers.split(",")
        for setup in args.setups.split(",")
    ]
    with ThreadPoolExecutor(args.parallel) as pool:
        rows = list(pool.map(lambda job: trial(*job, args), jobs))
    if args.out:
        with args.out.open("a", encoding="utf-8") as out:
            out.writelines(json.dumps(row) + "\n" for row in rows)
    table(rows)


if __name__ == "__main__":
    main()
