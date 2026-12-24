"""StateGuard under mcp-retry-lab: every arm, server, client and key policy.

    PYTHONPATH=<mcp-retry-lab>/src SG_STATEGUARD=<stateguard> python run.py --out runs

The lab's own ``trial()``, ``Client`` and ``check_retry()`` run unmodified. The only change is how
its server is started: ``subprocess.Popen`` puts the relay in front of the same command. Rows are
always counted in the lab's SQLite file, never through the relay.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import uuid
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from itertools import product
from pathlib import Path
from typing import Any

import mcp_retry_lab
from mcp_retry_lab import check_retry, cli

STATEGUARD = os.environ["SG_STATEGUARD"]
SERVERS = ("unsafe", "guarded")  # the lab's names: ignores the key / enforces it
CLIENTS = ("lab", "python-sdk")
KEYS = ("same", "fresh")  # the retry reuses its key, or makes a new one
HOLD = ["--hold-resends", "60"]
ARMS: dict[str, tuple[list[str], dict[str, Any]] | None] = {
    "direct": None,
    "relay": ([], {}),
    "hold": (HOLD, {"resend_ignore": ["key"]}),
    "hold-tool-error": ([*HOLD, "--held-as", "tool-error"], {"resend_ignore": ["key"]}),
    "keyed": (HOLD, {"resend_key": "key"}),
}


def relay(arm: str, work: Path) -> list[str]:
    spec = ARMS[arm]
    if spec is None:
        return []
    flags, effect = spec
    effects = work / "effects.json"
    entry = {"name": "book_slot", "effect": "non_idempotent", **effect}
    effects.write_text(json.dumps({"tools": [entry]}))
    return [STATEGUARD, "relay", "stdio", "--retry", "auto", "--effects", str(effects),
            "--audit", str(work / "audit.jsonl"), *flags, "--"]  # fmt: skip


def rows(path: Path) -> list[str]:
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        return [slot for (slot,) in db.execute("SELECT slot FROM bookings ORDER BY id")]


def lab_client(server: str, keys: str, prefix: list[str], work: Path) -> dict[str, Any]:
    """The lab's own client. ``same`` is its ``trial()`` as it stands."""
    popen = subprocess.Popen

    def behind_relay(command: list[str], **kwargs: Any) -> Any:
        return popen([*prefix, *command], stderr=subprocess.DEVNULL, **kwargs)

    subprocess.Popen = behind_relay  # type: ignore[assignment, misc]
    try:
        if keys == "same":
            report, conflict, _ = cli.trial(work, server)
            ids = [report["first_id"], report["retry_id"]]
            rejected = bool(conflict) if server == "guarded" else None
            return {"passed": report["passed"], "ids": ids, "conflict_rejected": rejected}
        path = work / f"{server}.db"
        with cli.subprocess.Popen(
            [sys.executable, "-m", "mcp_retry_lab.server", str(path), server],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8",
        ) as child:  # fmt: skip
            client = cli.Client(child)
            client.initialize()

            def invoke(_key: str, slot: str) -> str:
                result = client.call(f"try-{uuid.uuid4().hex[:8]}", slot)
                if result["isError"]:
                    raise RuntimeError(result["content"][0]["text"])
                return str(result["structuredContent"]["booking_id"])

            report = check_retry(invoke, lambda: len(rows(path)), key="any", slot=cli.SLOT)
            return {"passed": report.passed, "ids": [report.first_id, report.retry_id]}
    finally:
        subprocess.Popen = popen  # type: ignore[misc]


async def sdk_client(server: str, keys: str, prefix: list[str], work: Path) -> dict[str, Any]:
    """The official Python SDK's client, making the calls of the lab's test_mcp_sdk.py."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    command = [*prefix, sys.executable, "-m", "mcp_retry_lab.server",
               str(work / f"{server}.db"), server]  # fmt: skip
    env = {"PYTHONPATH": str(Path(mcp_retry_lab.__file__).resolve().parents[1])}
    params = StdioServerParameters(command=command[0], args=command[1:], env=env)
    out: dict[str, Any] = {"ids": []}
    with open(os.devnull, "w") as quiet:
        async with stdio_client(params, errlog=quiet) as (rx, tx), ClientSession(rx, tx) as session:
            await session.initialize()
            await session.list_tools()
            for attempt in range(2):
                key = cli.KEY if keys == "same" else f"try-{uuid.uuid4().hex[:8]}"
                try:
                    reply = await session.call_tool("book_slot", {"key": key, "slot": cli.SLOT})
                except Exception as exc:  # noqa: BLE001 -- what the caller would see
                    out["stopped"] = f"try {attempt + 1}: {type(exc).__name__}: {exc}"[:160]
                    break
                data = reply.model_dump(by_alias=True)
                if data.get("isError"):
                    out["tool_error"] = data["content"][0]["text"][:160]
                    break
                out["ids"].append(data["structuredContent"]["booking_id"])
    out["passed"] = len(out["ids"]) == 2 and len(set(out["ids"])) == 1
    return out


def one(cell: tuple[str, str, str, str, int]) -> dict[str, Any]:
    arm, server, client, keys, trial = cell
    record: dict[str, Any] = {
        "arm": arm, "server": server, "client": client, "keys": keys, "trial": trial}  # fmt: skip
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        prefix = relay(arm, work)
        try:
            if client == "lab":
                record |= lab_client(server, keys, prefix, work)
            else:
                record |= asyncio.run(sdk_client(server, keys, prefix, work))
        except Exception as exc:  # noqa: BLE001 -- the lab stops on what it does not expect
            record |= {"passed": False, "stopped": f"{type(exc).__name__}: {exc}"[:160]}
        saved = rows(work / f"{server}.db")
        record["rows"] = len(saved)
        audit = work / "audit.jsonl"
        if audit.exists():
            events = Counter(json.loads(line)["event"] for line in audit.read_text().splitlines())
            record["relay"] = {k: v for k, v in sorted(events.items()) if k.startswith("resend")}
    return record


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--trials", type=int, default=5)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    cells = list(product(ARMS, SERVERS, CLIENTS, KEYS, range(1, args.trials + 1)))
    with ProcessPoolExecutor(args.jobs) as pool:
        records = list(pool.map(one, cells))
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "retry.jsonl").open("w") as out:
        out.writelines(json.dumps(r) + "\n" for r in records)
    summary: dict[tuple[str, ...], Counter[str]] = {}
    for r in records:
        seen = "passed" if r["passed"] else "stopped" if "stopped" in r else (
            "tool error" if "tool_error" in r else "FAILED")  # fmt: skip
        cell = (r["arm"], r["server"], r["client"], r["keys"])
        summary.setdefault(cell, Counter())[f"{r['rows']} row(s), {seen}"] += 1
    for cell, seen in summary.items():
        print(*(f"{c:16}" for c in cell), dict(seen))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
