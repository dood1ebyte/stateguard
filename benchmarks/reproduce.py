# /// script
# requires-python = ">=3.11"
# dependencies = ["sguard[mcp]>=0.3.0"]
# ///
"""Run four of our tests on your machine and compare them with what we published.

    uv run https://raw.githubusercontent.com/dood1ebyte/stateguard/main/benchmarks/reproduce.py
    uv run benchmarks/reproduce.py                    # the same, in a copy of the repository
    python benchmarks/reproduce.py                    # with the one you have installed
    python benchmarks/reproduce.py --only relay-restart

A minute or two. No model, no account and no real service. It uses the newest sguard on PyPI. It
downloads mcp-retry-lab, which somebody else wrote, from GitHub, and our own repository if it is not
in it. It works in a temporary folder, and sends nothing to anyone. The last
thing it prints is a report that you can post. Exit code: 0 if everything matches, 1 if something
does not, 2 if a test could not run.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import version
from pathlib import Path
from typing import Any, NamedTuple

HERE = Path(__file__).resolve().parent
HOME = "https://github.com/dood1ebyte/stateguard"
LAB = "https://github.com/mekala27-45/mcp-retry-lab"
LAB_COMMIT = "5032c2cd12b72f0f0794690457c72c7d9760aa77"
REPORT = f"{HOME}/issues/new?template=reproduction.yml"


class Row(NamedTuple):
    test: str
    what: str
    published: str
    here: str


class NotRunError(Exception):
    """Why a test could not run on this machine."""


def run(*command: str, cwd: Path = HERE.parent, env: dict[str, str] | None = None) -> str:
    done = subprocess.run(command, cwd=cwd, env={**os.environ, **(env or {})}, text=True,
                          capture_output=True)  # fmt: skip
    if done.returncode:
        last = (done.stderr.strip() or done.stdout.strip() or "no output").splitlines()[-1]
        raise NotRunError(f"{Path(command[0]).name} ended with {done.returncode}: {last[:200]}")
    return done.stdout


def lines(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def stateguard() -> str:
    beside = shutil.which("stateguard", path=str(Path(sys.executable).parent))
    found = beside or shutil.which("stateguard")
    if not found:
        raise SystemExit("StateGuard is not installed: pip install 'sguard[mcp]'")
    return found


def refund_twice(work: Path) -> list[Row]:
    demo = str(HERE.parent / "examples" / "refund-twice" / "demo.py")
    rows = []
    for what, flags, published in (
        ("rupees refunded of 4999 owed, without StateGuard", [], "9998"),
        ("the same with StateGuard", ["--stateguard"], "4999"),
    ):
        last = run(sys.executable, demo, *flags).strip().splitlines()[-1]
        rows.append(Row("refund-twice", what, published, last.rstrip(".").split()[-1]))
    return rows


def retry_lab(work: Path) -> list[Row]:
    if not shutil.which("git"):
        raise NotRunError("git is not installed")
    lab, out = work / "mcp-retry-lab", work / "runs"
    run("git", "clone", "--quiet", LAB, str(lab))
    run("git", "-C", str(lab), "checkout", "--quiet", LAB_COMMIT)
    folder = HERE / "mcp-retry-lab"
    env = {"PYTHONPATH": str(lab / "src"), "SG_STATEGUARD": stateguard()}
    run(sys.executable, str(folder / "run.py"), "--out", str(out), cwd=folder, env=env)
    ours, here = lines(folder / "runs" / "retry.jsonl"), lines(out / "retry.jsonl")

    def twice(runs: list[dict[str, Any]], arm: str) -> str:
        cell = [r for r in runs if (r["arm"], r["server"], r["keys"]) == (arm, "guarded", "fresh")]
        return f"{sum(r['rows'] > 1 for r in cell)} of {len(cell)}"

    def cells(runs: list[dict[str, Any]]) -> Counter[tuple[Any, ...]]:
        names = ("arm", "server", "client", "keys", "rows", "passed")
        return Counter(tuple(r.get(name) for name in names) for r in runs)

    same = (cells(ours) & cells(here)).total()
    new_key = "booked twice when the retry has a new key"
    direct = twice(ours, "direct"), twice(here, "direct")
    whole = f"{len(ours)} of {len(ours)}", f"{same} of {len(here)}"
    return [
        Row("mcp-retry-lab", f"{new_key}, without StateGuard", *direct),
        Row("mcp-retry-lab", f"{new_key}, with it", twice(ours, "keyed"), twice(here, "keyed")),
        Row("mcp-retry-lab", "runs that end as published", *whole),
    ]


def lost_response(work: Path) -> list[Row]:
    out = work / "lost.jsonl"
    script = str(HERE / "lost-response" / "run.py")
    run(sys.executable, script, "--runs", "5", "--stateguard", stateguard(), "--out", str(out))
    rows = []
    for arm, what in (
        ("baseline", "charged twice after a lost answer, without StateGuard"),
        ("hold", "the same with StateGuard"),
    ):
        ours, here = (
            [r["effects"] for r in lines(path) if r["arm"] == arm]
            for path in (HERE / "lost-response" / "results.jsonl", out)
        )
        published = sum(effects > 1 for effects in ours) * len(here) // len(ours)
        got = sum(effects > 1 for effects in here)
        rows.append(Row("lost-response", what, f"{published} of {len(here)}", f"{got} of 5"))
    return rows


def relay_restart(work: Path) -> list[Row]:
    if os.name == "nt":
        raise NotRunError("it needs SIGKILL, which Windows does not have")
    out = work / "restart.jsonl"
    script = str(HERE / "relay-restart" / "run.py")
    run(sys.executable, script, "--trials", "60", "--seed", "1", "--out", str(out))
    trials = lines(out)
    rows = []
    for arm, wanted, what, published in (
        ("hold", 2, "refunded twice after the relay was killed, without a record on disk", "most"),
        ("hold+record", 2, "the same with a record", "0 of 60"),
        ("key+record", 1, "refunded exactly once, with a record and a key", "60 of 60"),
    ):
        cell = [r["refunds"] for r in trials if r["arm"] == arm]
        got = sum(refunds == wanted for refunds in cell)
        here = f"{got} of {len(cell)}"
        if published == "most":  # which trials are hit depends on the machine's speed
            published = "more than half" if got > len(cell) / 2 else published
            here = f"more than half ({here})" if got > len(cell) / 2 else here
        rows.append(Row("relay-restart", what, published, here))
    return rows


TESTS: dict[str, Callable[[Path], list[Row]]] = {
    "refund-twice": refund_twice,
    "mcp-retry-lab": retry_lab,
    "lost-response": lost_response,
    "relay-restart": relay_restart,
}


def from_our_repository() -> int:
    """This file came alone, by its address: fetch the tests it runs, and run it beside them."""
    if not shutil.which("git"):
        raise SystemExit("git is not installed")
    with tempfile.TemporaryDirectory() as name:
        print(f"Downloading {HOME}.", flush=True)
        subprocess.run(["git", "clone", "--quiet", "--depth", "1", HOME, name], check=True)
        script = Path(name) / "benchmarks" / "reproduce.py"
        return subprocess.call([sys.executable, str(script), *sys.argv[1:]])


def matches(row: Row) -> bool:
    return row.here.startswith(row.published)


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--only", nargs="+", choices=TESTS, default=list(TESTS), metavar="TEST",
                        help=f"run only these: {', '.join(TESTS)}")  # fmt: skip
    chosen = parser.parse_args().only
    if not (HERE / "lost-response").is_dir():
        return from_our_repository()
    # Nothing you run here is counted, and nothing is added to your own activity log.
    os.environ |= {"STATEGUARD_TELEMETRY": "off", "STATEGUARD_ACTIVITY": "off"}
    installed = f"sguard {version('sguard')}, mcp {version('mcp')}"
    print(f"Running {', '.join(chosen)} with {installed}. A minute or two.", flush=True)

    table = ["| test | what is counted | published | here | |", "|---|---|---|---|---|"]
    different = missing = 0
    with tempfile.TemporaryDirectory() as name, ThreadPoolExecutor() as pool:
        started = []
        for test in chosen:
            work = Path(name) / test
            work.mkdir()
            started.append((test, pool.submit(TESTS[test], work)))
        for test, future in started:
            try:
                for row in future.result():
                    different += not matches(row)
                    verdict = "same" if matches(row) else "**different**"
                    table.append(f"| {' | '.join(row)} | {verdict} |")
            except NotRunError as why:
                missing += 1
                table.append(f"| {test} | not run: {why} | | | |")

    machine = f"{platform.system()} {platform.machine()}, Python {platform.python_version()}"
    print("\n" + "\n".join(table) + f"\n\n{installed}, {machine}\n")
    if different:
        print("Something is different on your machine. We would very much like to see it:")
    else:
        print("If you post the table, others can see that somebody besides us has run this:")
    print(REPORT)
    return 1 if different else 2 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
