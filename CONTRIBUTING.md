# Contributing

The most useful thing you can bring is something that happened: a refund, booking or email that went
out twice, or a tool call nobody could tell the outcome of. [Open a field report](https://github.com/dood1ebyte/stateguard/issues/new?template=field-report.yml),
also when StateGuard did not help.

## Add or correct an MCP server

StateGuard keeps [a record of popular MCP servers](docs/KNOWN_SERVERS.md): which of their tools change
something, and which tool shows whether a call ran. If yours is missing or wrong,
[tell us here](https://github.com/dood1ebyte/stateguard/issues/new?template=mcp-server.yml). A package
name and one tool are enough.

If you maintain the server, marking the tools in the server itself (`readOnlyHint`,
`destructiveHint`, `idempotentHint`) is better still: every client gains from it, and StateGuard then
goes by what the server says.

Entries come from reading a server's published source, or its vendor's documentation. We never guess
one, and never run a server to find out.

## Change the code

```bash
git clone https://github.com/dood1ebyte/stateguard && cd stateguard
pip install -e ".[all]"
ruff check src/ tests/ && ruff format --check src/ tests/ && mypy --strict src/
pytest -n 8  # leave out -n 8 to debug one test
```

- The core has no runtime dependencies, and a test keeps it that way.
- A change in what the relay does needs a test that fails without it.
- Numbers in the README come from tests that are in the repository, with their failures.

Questions are welcome in [Discussions](https://github.com/dood1ebyte/stateguard/discussions).
