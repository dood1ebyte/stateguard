"""
The lost-response retry of MCP issue #3394, rebuilt from its description, with and without
StateGuard in front of the server.

The issue (modelcontextprotocol/modelcontextprotocol#3394) reports "2 external effects for 1 logical
operation", 20 of 20 runs: the answer to the first ``tools/call`` of a non-idempotent tool is lost
after the tool ran; the client times out, sends ``notifications/cancelled``, and the application
calls again once with identical arguments and a new request id. Its scripts are not public, so this
is a reconstruction of the described setup, not the author's code. One difference: the issue ran
client and server in one process over memory streams; here they are separate processes over stdio,
so that a relay can stand between them.

    python run.py [--runs 20] [--stateguard stateguard]

Arms:

* ``baseline``: client -> drop_first_answer -> server.
* ``auto``: client -> ``stateguard relay stdio --retry auto --effects effects.json`` -> ...
* ``hold``: the same, plus ``--hold-resends 60``.

Each run uses a fresh ledger and order id, and counts the ledger's lines (the effects).
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

import anyio
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

HERE = Path(__file__).resolve().parent
TIMEOUT = 2.0  # the client's read timeout for one call, seconds


def arm_command(arm: str, stateguard: str, ledger: Path) -> list[str]:
    server = [sys.executable, str(HERE / "drop_first_answer.py"), "--",
              sys.executable, str(HERE / "server.py"), str(ledger)]  # fmt: skip
    if arm == "baseline":
        return server
    relay = [
        stateguard,
        "relay",
        "stdio",
        "--retry",
        "auto",
        "--effects",
        str(HERE / "effects.json"),
    ]
    if arm == "hold":
        relay += ["--hold-resends", "60"]
    return [*relay, "--", *server]


async def one_run(arm: str, stateguard: str, workdir: Path, n: int) -> dict[str, Any]:
    ledger = workdir / f"{arm}-{n}.ledger"
    ledger.write_text("")
    command = arm_command(arm, stateguard, ledger)
    params = StdioServerParameters(command=command[0], args=command[1:])
    arguments = {"order_id": f"order-{arm}-{n}", "amount_cents": 2500}
    attempts: list[str] = []
    with open(workdir / f"{arm}-{n}.stderr", "w") as errlog:
        async with (
            stdio_client(params, errlog=errlog) as (read, write),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            for _ in range(2):  # the application retries once, identical arguments, new id
                try:
                    result = await session.call_tool(
                        "create_charge", arguments, read_timeout_seconds=TIMEOUT
                    )
                except Exception as exc:  # noqa: BLE001 -- the outcome is what we record
                    attempts.append(f"error: {exc}"[:240])
                    continue
                text = " ".join(getattr(c, "text", "") for c in result.content)
                attempts.append(("tool error: " if result.is_error else "ok: ") + text[:200])
                break
            await anyio.sleep(0.5)  # let a late write land before counting
    effects = len([x for x in ledger.read_text().splitlines() if x.strip()])
    return {"arm": arm, "run": n, "effects": effects, "attempts": attempts}


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=20)
    ap.add_argument("--stateguard", default=shutil.which("stateguard") or "stateguard")
    ap.add_argument("--out", default=str(HERE / "results.jsonl"))
    args = ap.parse_args()
    workdir = Path(tempfile.mkdtemp(prefix="lost-response-"))
    with open(args.out, "w") as out:
        for arm in ("baseline", "auto", "hold"):
            counts: dict[int, int] = {}
            for n in range(1, args.runs + 1):
                record = await one_run(arm, args.stateguard, workdir, n)
                out.write(json.dumps(record) + "\n")
                counts[record["effects"]] = counts.get(record["effects"], 0) + 1
            print(f"{arm:<9} effects per run: {dict(sorted(counts.items()))}", flush=True)


if __name__ == "__main__":
    anyio.run(main)
