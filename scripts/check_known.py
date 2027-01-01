"""Check ``src/stateguard/known.json`` against the packages it describes.

    python scripts/check_known.py [PART OF A NAME]

Downloads each package from npm or PyPI at its latest version, or a program's source from GitHub at
its latest tag, and looks for every tool name on record in the files. Nothing in a package is run
or imported. It reports tool names that are gone, tool names the package has gained, and packages
that have moved on from the version on record.
Exit 1 when a name on record is gone: read the new source, then correct the entry and its version.

A finding here is a reason to read, not a result: whether a tool writes, and whether a repeat does
it again, is read in the source by a person.
"""

from __future__ import annotations

import io
import json
import re
import sys
import tarfile
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

RECORD = Path(__file__).parent.parent / "src" / "stateguard" / "known.json"
AGENT = {"User-Agent": "known-servers-check/1.0"}
LARGEST = 60_000_000
#: Where a package keeps the tools it serves, when that is another package. The version on record is
#: then that package's.
INSIDE = {
    "npm:@paypal/mcp": "npm:@paypal/agent-toolkit",
    "npm:@mondaydotcomorg/monday-api-mcp": "npm:@mondaydotcomorg/agent-toolkit",
    "npm:@phantom/mcp-server": "npm:@phantom/cli",
    "npm:@contentful/mcp-server": "npm:@contentful/mcp-tools",
}
#: Programs whose source is on GitHub.
PROGRAMS = {
    "docker:ghcr.io/github/github-mcp-server": "github/github-mcp-server",
    "docker:razorpay/mcp": "razorpay/razorpay-mcp-server",
}
#: Prefixes the server adds to a tool name when it starts, so the source has the rest.
ADDED = re.compile(r"^(jira_|confluence_|API-)")


def in_source(tool: str) -> str:
    """A pattern for *tool* as the source writes it (Lark's has dots for the underscores)."""
    return (
        "(?:"
        + "|".join(re.escape(t) for t in (tool, ADDED.sub("", tool))).replace("_", "[._]")
        + ")"
    )


def fetch(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60) as answer:
        data: bytes = answer.read(LARGEST + 1)
    if len(data) > LARGEST:
        raise ValueError("larger than this script reads")
    return data


def words(archive: tarfile.TarFile) -> str:
    files = [archive.extractfile(m) for m in archive if m.isfile()]
    return "\n".join(f.read().decode("utf-8", "replace") for f in files if f is not None)


def tagged(repository: str) -> tuple[str, str]:
    """The source of a GitHub repository at its highest version tag."""
    refs = fetch(f"https://github.com/{repository}.git/info/refs?service=git-upload-pack").decode()
    tags = re.findall(r"refs/tags/v(\d+\.\d+\.\d+)$", refs, re.MULTILINE)
    version = max(tags, key=lambda tag: [int(part) for part in tag.split(".")])
    data = fetch(f"https://codeload.github.com/{repository}/tar.gz/refs/tags/v{version}")
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        return version, words(archive)


def source(name: str) -> tuple[str, str]:
    """The latest version of a package, and the text of its files."""
    if name in PROGRAMS:
        return tagged(PROGRAMS[name])
    kind, _, package = name.partition(":")
    if kind == "npm":
        about = json.loads(
            fetch(f"https://registry.npmjs.org/{package.replace('/', '%2f')}/latest")
        )
        with tarfile.open(fileobj=io.BytesIO(fetch(about["dist"]["tarball"]))) as archive:
            return about["version"], words(archive)
    about = json.loads(fetch(f"https://pypi.org/pypi/{package}/json"))
    wheel = next(u for u in about["urls"] if u["packagetype"] == "bdist_wheel")
    with zipfile.ZipFile(io.BytesIO(fetch(wheel["url"]))) as archive:
        text = "\n".join(archive.read(n).decode("utf-8", "replace") for n in archive.namelist())
    return about["info"]["version"], text


def check(entry: dict[str, Any]) -> tuple[bool, str]:
    name = next((n for n in entry["names"] if n.startswith(("npm:", "pypi:"))), entry["names"][0])
    tools = {t for kind in ("read", "write", "repeatable", "keys") for t in entry.get(kind, ())}
    tools |= set(entry.get("shown_by", {}).values())
    if entry.get("basis") == "docs":
        return True, f"{name}: hosted; compare it with the vendor's documentation"
    try:
        version, text = source(INSIDE.get(name, name))
    except (OSError, ValueError, KeyError, StopIteration) as exc:
        return False, f"{name}: could not be read ({type(exc).__name__}: {exc})"
    gone = sorted(t for t in tools if not re.search(rf"\b{in_source(t)}\b", text))
    declared = r"""(?:name|method)["']?\s*[:=]\s*["']([a-z]+(?:[_-][a-z]+)+)["']"""
    gained = sorted(set(re.findall(declared, text)) - tools)
    says = [f"{name}: {len(tools)} tools"]
    if version != entry["version"]:
        says.append(f"on record {entry['version']}, latest {version}")
    if gone:
        says.append(f"GONE: {', '.join(gone)}")
    if gained and version != entry["version"]:
        says.append(f"also has: {', '.join(gained[:20])}")
    return not gone, "; ".join(says)


def main() -> int:
    wanted = sys.argv[1] if len(sys.argv) > 1 else ""
    entries = json.loads(RECORD.read_text(encoding="utf-8"))["servers"]
    entries = [e for e in entries if any(wanted in n for n in e["names"])]
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(check, entries))
    for _, line in results:
        print(line)
    return 0 if all(fine for fine, _ in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
