# The 2026-07-28 MCP revision and re-issued tool calls

**The rule.** The 2026-07-28 revision removed stream resumability from Streamable HTTP. A
broken response stream loses the in-flight request, and the client must re-issue it as a
new request with a new request ID.

**The gap.** `tools/call` carries no idempotency or deduplication key. The `idempotentHint`
annotation describes a tool; nothing enforces it. A re-issued call is a new request to the
server.

**The consequence.** For a tool with a side effect, a re-issue after a lost answer can run
the effect again. Clients that decline to re-issue avoid the duplicate but cannot tell the
model whether the first call ran.

**Where this is being discussed.**
[modelcontextprotocol #3394](https://github.com/modelcontextprotocol/modelcontextprotocol/issues/3394)
asks whether the specification should describe the outcome as ambiguous. Reports of the
behaviour in clients and frameworks are linked from the [README](../../README.md).

**What StateGuard does about it.** It sits between client and server and re-issues only
calls that are safe to repeat: declared reads, and calls the server deduplicates by key. Any
other lost write is answered "outcome unknown". See
[the two-minute quick start](../../README.md#try-it-in-two-minutes) and, for server authors,
[how to make a server answer "did it run?"](server-authors.md).
