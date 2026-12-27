"""How often a tool's name is right about what the tool does, by the tools in known.json.

    python scripts/check_names.py

Exit 1 when ``stateguard.names`` has become worse than its docstring says.
"""

from collections import Counter

from stateguard import names
from stateguard.known import servers


def main() -> int:
    tools = [(s.names[0], tool, kind) for s in servers() for tool, kind in s.kinds.items()]
    said = {word: [t for t in tools if names.says(t[1]) == word] for word in ("read", "new")}
    counts = {word: Counter(kind for *_, kind in found) for word, found in said.items()}
    new, read = counts["new"], counts["read"]
    print(f"{len(tools)} tools of {len(servers())} servers, read from source or documentation")
    print(f"name says new:  {new.total():5}  {dict(new)}")
    print(f"name says read: {read.total():5}  {dict(read)}")
    for word, wrong in (("new", "read"), ("read", "write")):
        for server, tool, kind in said[word]:
            if kind == wrong:
                print(f"  {server} {tool}: the name says {word}, it is a {kind}")
    good = new["read"] <= 2 and new["write"] >= 0.85 * new.total() and read["write"] <= 5
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
