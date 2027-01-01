"""
``stateguard score``: how reliable the servers and agents on this machine were, from what
StateGuard saw (``~/.stateguard/activity``, see :mod:`stateguard.activity`). Nothing is sent.

What is measured, and what is not:

* A server's **clear answers**: of the calls that reached it, those that the agent got an answer to
  that says what happened. An error counts as one: "no such order" is an answer. Lost are the calls
  whose reply never came or hid whether the call ran, also where StateGuard asked again and got it.
* An agent's **calls right the first time**: those whose arguments fitted the tool's schema. Whether
  it was the right call to make, or the answer was true, is not known here.
* A share of a few calls says little, so the range is given in which the true one most likely is
  (95%, Wilson), and below ``ENOUGH`` calls only that it is too early to say.
"""

from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

from stateguard.activity import _plain, read
from stateguard.adapters.mcp.incidence import failed, unresolved, wilson

__all__ = ["ENOUGH", "main", "scores"]

#: Fewer calls than this get no share.
ENOUGH = 20
_UNNAMED = "unnamed agent"


class _Count:
    """The calls of one tool, server or agent."""

    def __init__(self) -> None:
        self.calls = self.reached = self.lost = self.errors = self.recovered = 0
        self.checked = self.wrong = self.repaired = self.repeats = self.crashes = self.off_form = 0
        self.ms: list[float] = []

    def add(self, line: Mapping[str, Any]) -> None:
        self.crashes += line.get("what") == "crashed"
        self.off_form += str(line.get("what")).startswith("answer_")
        if "how" not in line:
            return
        how = str(line["how"])
        self.calls += 1
        if how == "paused":
            return
        if how == "repeat_stopped":
            self.repeats += 1
            return
        wrote = line.get("wrote")
        self.checked += 1
        self.wrong += wrote is not None
        self.repaired += wrote == "repaired"
        again = how.startswith("recovered")
        erred = again and line.get("why") == "resent"  # it did answer: with an error, at first
        lost = unresolved(how) or (again and not erred) or line.get("lost") is True
        if failed(how) and not lost:
            return  # it never reached the server
        self.reached += 1
        self.lost += lost
        self.recovered += again and not (erred and line.get("error") is True)
        self.errors += not lost and (erred or line.get("error") is True or how == "answered_error")
        if not lost and isinstance(line.get("ms"), int | float):
            self.ms.append(line["ms"])

    def server(self) -> dict[str, Any]:
        return {
            "calls": self.reached,
            "clear_answers": _share(self.reached - self.lost, self.reached),
            "lost": self.lost,
            "recovered": self.recovered,
            "errors": self.errors,
            "off_form": self.off_form,
            "crashes": self.crashes,
            "ms_usual": _at(self.ms, 0.5),
            "ms_slow": _at(self.ms, 0.95),
        }

    def agent(self) -> dict[str, Any]:
        return {
            "calls": self.calls,
            "right_first_time": _share(self.checked - self.wrong, self.checked),
            "wrong": self.wrong,
            "repaired": self.repaired,
            "repeats_stopped": self.repeats,
        }


def _share(k: int, n: int) -> dict[str, Any] | None:
    if n < ENOUGH:
        return None
    low, high = wilson(k, n)
    return {"share": round(k / n, 4), "low": round(low, 4), "high": round(high, 4)}


def _at(values: list[float], part: float) -> float | None:
    """The value that *part* of them do not exceed."""
    return sorted(values)[max(0, math.ceil(part * len(values)) - 1)] if values else None


def scores(lines: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Of activity lines: every server with its tools, and every agent program, most used first."""
    servers: dict[str, _Count] = defaultdict(_Count)
    tools: dict[str, dict[str, _Count]] = defaultdict(lambda: defaultdict(_Count))
    agents: dict[str, _Count] = defaultdict(_Count)
    for line in lines:
        server = str(line["server"])
        servers[server].add(line)
        if line.get("tool") is not None:
            tools[server][str(line["tool"])].add(line)
        if "how" in line:
            agents[str(line.get("client") or _UNNAMED)].add(line)

    def most(of: Mapping[str, _Count]) -> list[tuple[str, _Count]]:
        return sorted(of.items(), key=lambda one: (-one[1].calls, one[0]))

    return {
        "servers": {
            name: {
                **count.server(),
                "tools": {
                    tool: {k: v for k, v in one.server().items() if k != "crashes"}
                    for tool, one in most(tools[name])
                },
            }
            for name, count in most(servers)
        },
        "agents": {name: count.agent() for name, count in most(agents)},
    }


def _percent(share: float, *, up: bool = False) -> str:
    """Never 100% for less than all, or 0% for more than none."""
    tenths = math.ceil(share * 1000) if up else math.floor(share * 1000)
    return f"{tenths / 10:g}%"


def _said(share: Mapping[str, Any] | None, calls: int) -> str:
    if share is None:
        return "too early to say" if calls else "-"
    low, high = _percent(share["low"]).rstrip("%"), _percent(share["high"], up=True)
    return f"{_percent(share['share'])} ({low}-{high})"


def _time(ms: float | None) -> str:
    if ms is None:
        return "-"
    return f"{ms:.0f} ms" if ms < 1000 else f"{ms / 1000:.1f} s"


def _table(title: str, heads: list[str], rows: list[list[str]]) -> None:
    table = [[title, *heads], *rows]
    widths = [max(len(row[i]) for row in table) for i in range(len(heads) + 1)]
    for row in table:
        cells = [cell.rjust(width) for cell, width in zip(row[1:], widths[1:], strict=True)]
        print("  ".join([row[0].ljust(widths[0]), *cells]).rstrip())


def main(argv: list[str]) -> int:
    """``stateguard score [SERVER] [--days N] [--json]``."""
    parser = argparse.ArgumentParser(
        prog="stateguard score",
        description="How reliable your MCP servers and your agents were, from the calls that went "
        "through StateGuard on this machine. Nothing is sent anywhere.",
        allow_abbrev=False,
    )
    parser.add_argument("server", nargs="?", help="Each tool of the servers with this in the name.")
    parser.add_argument("--days", type=int, default=30, help="How far back (default: 30).")
    parser.add_argument("--json", action="store_true", help="Machine-readable, with every tool.")
    args = parser.parse_args(argv)
    wanted = (args.server or "").lower()
    found = scores(
        line for line in read(args.days, every_call=True) if wanted in line["server"].lower()
    )
    if args.json:
        print(json.dumps({"days": args.days, "enough": ENOUGH, **found}, indent=1))
        return 0
    if not found["servers"]:
        print(f"No tool calls through StateGuard on this machine in the last {args.days} days.")
        print(
            "'stateguard install' guards this project's servers; 'stateguard demo' shows it work."
        )
        return 0

    def row(name: str, one: Mapping[str, Any]) -> list[str]:
        return [
            _plain(name, 40),
            str(one["calls"]),
            _said(one["clear_answers"], one["calls"]),
            str(one["lost"]),
            str(one["errors"]),
            str(one["off_form"]),
            str(one.get("crashes", "")),
            _time(one["ms_usual"]),
            _time(one["ms_slow"]),
        ]

    rows = []
    for name, one in found["servers"].items():
        rows.append(row(name, one))
        if args.server:
            rows += [row(f"  {tool}", of) for tool, of in one["tools"].items()]
    print(f"The last {args.days} days on this machine\n")
    _table(
        "server",
        ["calls", "clear answers", "lost", "errors", "not as promised", "crashes", "usual", "slow"],
        rows,
    )
    print()
    _table(
        "agent",
        ["calls", "right first time", "written wrong", "of these repaired", "repeats stopped"],
        [
            [
                _plain(name, 40),
                str(one["calls"]),
                _said(one["right_first_time"], one["calls"]),
                str(one["wrong"]),
                str(one["repaired"]),
                str(one["repeats_stopped"]),
            ]
            for name, one in found["agents"].items()
        ],
    )
    print(
        "\nClear answers: the agent knew what happened, also when it was an error.\n"
        "Lost: no reply came, or one that hid whether the call ran.\n"
        "Not as promised: the answer did not have the form that the tool declares.\n"
        "Right first time: the arguments fitted the tool.\n"
        "In brackets: where the true share most likely is, judging by this many calls.\n"
        "Slow: 1 call in 20 took longer."
    )
    if not args.server:
        print("For each tool: stateguard score SERVER")
    return 0
