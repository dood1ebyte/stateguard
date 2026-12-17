"""Side by side, per case, scenario and variant: money moved, and what each call returned.

    python3 compare.py baseline=runs/baseline.jsonl shadow=runs/shadow.jsonl ...

Reads double-take layer-1 records (the latest record per case, scenario and variant wins).
"""

from __future__ import annotations

import json
import sys
from typing import Any

KIND = {
    "success": "ok",
    "error_flagged": "error",
    "error_as_text": "error-text",
    "empty": "empty",
    "client_timeout": "client timeout",
    "jsonrpc_error": "protocol error",
    "other": "other",
    "server_exited": "server exited",
}

Key = tuple[str, str, str]


def load(path: str) -> dict[Key, dict[str, Any]]:
    records: dict[Key, dict[str, Any]] = {}
    with open(path) as f:
        for line in f:
            r = json.loads(line)
            records[(r["case"], r["scenario"], json.dumps(r["variants"], sort_keys=True))] = r
    return records


def cell(r: dict[str, Any] | None) -> str:
    if r is None:
        return "—"
    if r.get("harness_error"):
        return "HARNESS ERROR"
    calls = " / ".join(KIND.get(c["kind"], c["kind"]) for c in r.get("calls", []))
    return f"**{r['moved_count']}** ({calls})"


def main() -> None:
    arms = [arg.split("=", 1) for arg in sys.argv[1:]]
    data = {name: load(path) for name, path in arms}
    keys: list[Key] = []
    for name, _ in arms:
        keys += [k for k in data[name] if k not in keys]
    print("| case | scenario | variant | " + " | ".join(n for n, _ in arms) + " |")
    print("|---|---|---|" + "---|" * len(arms))
    for case, scenario, variant in keys:
        shown = "" if variant == "{}" else variant
        row = " | ".join(cell(data[n].get((case, scenario, variant))) for n, _ in arms)
        print(f"| {case} | {scenario} | {shown} | {row} |")


if __name__ == "__main__":
    main()
