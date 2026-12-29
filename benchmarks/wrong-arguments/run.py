# /// script
# requires-python = ">=3.11"
# dependencies = ["jsonschema", "sguard"]
# ///
"""
An agent gets one argument of a call slightly wrong. Does the call still do what was meant?

    uv run run.py [--github CLONE] [--out results.jsonl]

The tools are real: the published definitions of four reference MCP servers (in this repository's
tests) and, with ``--github``, those of GitHub's MCP server, read from a clone of it. For every
argument of every tool that a slip applies to, one call is made that is right but for that slip. No
model is involved, and no real server: ``server.py`` checks each call against the tool's own schema.
"""

import argparse
import json
import re
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
#: The slip StateGuard leaves alone, counted on its own.
OPTIONAL = "optional, a letter missing"
CORPUS = HERE.parent.parent / "tests" / "adapters" / "jsonschema" / "corpus" / "schemas"


def published(github: Path | None) -> list[dict[str, Any]]:
    tools = []
    for file in sorted(CORPUS.glob("*.json")):
        found = json.loads(file.read_text(encoding="utf-8"))["tools"]
        tools += [{**tool, "name": f"{file.stem[11:]}.{tool['name']}"} for tool in found]
    if github:
        snaps = sorted((github / "pkg" / "github" / "__toolsnaps__").glob("*.snap"))
        for file in snaps:
            tool = json.loads(file.read_text(encoding="utf-8"))
            if isinstance(tool, dict) and tool.get("inputSchema"):
                name = f"github.{file.stem}"
                tools.append({"name": name, "inputSchema": tool["inputSchema"]})
    return tools


def value(name: str, schema: dict[str, Any]) -> Any:
    """A value the schema allows, or None for a schema this script does not read."""
    if "enum" in schema:
        return schema["enum"][-1]
    kind = schema.get("type")
    if kind == "string":
        return {"date-time": "2026-12-29T10:00:00Z"}.get(schema.get("format", ""), f"a {name}")
    if kind in ("integer", "number"):
        return min(max(7, schema.get("minimum", 7)), schema.get("maximum", 7))
    if kind == "boolean":
        return True
    if kind == "array" and schema.get("items", {}).get("type") == "string":
        return [value(name, schema["items"])]
    return None


def slips(tool: dict[str, Any]) -> Iterator[tuple[str, str, dict[str, Any], dict[str, Any] | None]]:
    """(slip, field, what is sent, what was meant: None where only a guess could tell)."""
    schema = tool["inputSchema"]
    fields, needed = schema.get("properties", {}), schema.get("required") or []
    right = {name: value(name, fields[name]) for name in needed}
    if None in right.values():
        return
    for name, field in fields.items():
        meant = {**right, name: value(name, field)}
        if meant[name] is None:
            continue
        rest = {key: known for key, known in meant.items() if key != name}
        if name in needed:
            snake = re.sub(r"(?<=[a-z])([A-Z])", r"_\1", name).lower()
            camel = re.sub(r"_([a-z])", lambda match: match[1].upper(), name)
            other = snake if snake != name else camel
            if other != name:
                yield "name in another style", name, {**rest, other: meant[name]}, meant
            if len(name) >= 5:
                yield (
                    "name with a letter missing",
                    name,
                    {**rest, name[:2] + name[3:]: meant[name]},
                    meant,
                )
            if "default" not in field:
                yield "left out, no default", name, rest, None
        elif len(name) >= 5:
            yield OPTIONAL, name, {**rest, name[:2] + name[3:]: meant[name]}, meant
        if field.get("type") in ("integer", "number"):
            yield "number as text", name, {**rest, name: str(meant[name])}, meant
            yield "word for a number", name, {**rest, name: "a few"}, None
            if "maximum" in field:
                yield "number out of range", name, {**rest, name: field["maximum"] + 1}, None
        if field.get("type") == "array":
            yield "list as text", name, {**rest, name: json.dumps(meant[name])}, meant
        if "enum" in field and isinstance(meant[name], str):
            written = meant[name].upper() if meant[name].islower() else meant[name].lower()
            if written != meant[name] and written not in field["enum"]:
                yield "option in the wrong case", name, {**rest, name: written}, meant
            yield "option that does not exist", name, {**rest, name: "something else"}, None


def ask(command: list[str], calls: list[tuple[str, dict[str, Any]]]) -> list[dict[str, Any]]:
    """Every call's answer, from one server."""
    hello = {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "wrong-arguments", "version": "1"},
    }
    asked = [("initialize", hello), ("tools/list", {})]
    asked += [("tools/call", {"name": name, "arguments": sent}) for name, sent in calls]
    answers = []
    with subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True
    ) as server:
        assert server.stdin and server.stdout
        for number, (method, params) in enumerate(asked):
            message = {"jsonrpc": "2.0", "id": number, "method": method, "params": params}
            server.stdin.write(json.dumps(message) + "\n")
            if method == "initialize":
                ready = {"jsonrpc": "2.0", "method": "notifications/initialized"}
                server.stdin.write(json.dumps(ready) + "\n")
            server.stdin.flush()
            while (said := json.loads(server.stdout.readline())).get("id") != number:
                pass
            answers.append(said)
        server.stdin.close()
    return answers[2:]


def outcome(answer: dict[str, Any], meant: dict[str, Any] | None) -> str:
    text = answer["result"]["content"][0]["text"] if "result" in answer else ""
    got = json.loads(text) if text.startswith("{") else {}
    if "accepted" not in got:
        return "not run"
    return "as meant" if got["accepted"] == meant else "something else"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--github", type=Path, help="a clone of github/github-mcp-server")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    tools = published(args.github)
    cases = [(tool["name"], *slip) for tool in tools for slip in slips(tool)]
    with tempfile.TemporaryDirectory() as folder:
        listing = Path(folder) / "tools.json"
        listing.write_text(json.dumps(tools), encoding="utf-8")
        server = [sys.executable, str(HERE / "server.py"), str(listing)]
        guard = [sys.executable, "-m", "stateguard", "guard", "--"]
        calls = [(name, sent) for name, _, _, sent, _ in cases]
        arms = {"none": ask(server, calls), "guard": ask([*guard, *server], calls)}
    rows = []
    for number, (name, slip, field, _, meant) in enumerate(cases):
        ends = {arm: outcome(answers[number], meant) for arm, answers in arms.items()}
        kind = "only a guess" if meant is None else "one right fix"
        kind = "optional" if slip == OPTIONAL else kind
        said = json.dumps(arms["guard"][number])
        # Stopped by StateGuard, not by the server's own check, and with the field named.
        held = ends["guard"] == "not run" and "The arguments were not sent" in said
        named = held and re.search(rf"remain: [^)]*'{re.escape(field)}'", said) is not None
        rows.append({"tool": name, "slip": slip, "kind": kind, **ends, "held_and_named": named})
    if args.out:
        args.out.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    print(f"{len(tools)} tools, {len({row['tool'] for row in rows})} with a call to get wrong")
    print(f"{'slip':30s}{'setup':8s}{'calls':>6s}{'as meant':>10s}{'not run':>9s}{'else':>6s}")
    for kind in ("one right fix", "only a guess", "optional"):
        some = [row for row in rows if row["kind"] == kind]
        for slip in dict.fromkeys(row["slip"] for row in some):
            for arm in arms:
                ends = Counter(row[arm] for row in some if row["slip"] == slip)
                print(f"{slip:30s}{arm:8s}{ends.total():6d}{ends['as meant']:10d}", end="")
                print(f"{ends['not run']:9d}{ends['something else']:6d}")
        for arm in arms:
            ends = Counter(row[arm] for row in some)
            print(f"{'ALL: ' + kind:30s}{arm:8s}{ends.total():6d}{ends['as meant']:10d}", end="")
            print(f"{ends['not run']:9d}{ends['something else']:6d}")
    named = sum(row["held_and_named"] for row in rows if row["kind"] == "only a guess")
    print(f"only a guess: StateGuard held {named} itself and named the field")


if __name__ == "__main__":
    main()
