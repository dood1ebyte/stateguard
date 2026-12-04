# Make your MCP server answer "did it run?"

Clients are being changed to stop re-sending writes after a lost answer. That stops the
duplicate, but it leaves the agent with "outcome unknown". Only the server can turn that
into "it ran, and here is the result". This page shows how, for a server you maintain.

## The contract, in one paragraph

A client puts an idempotency key in `params._meta["io.stateguard/idempotencyKey"]`. The
server keeps each key with its result. A second call with the same key gets the first
result back and does not run the tool again. A tool that honours keys says so in its
listing: `_meta["io.stateguard/idempotency"] = {"version": 1}`. The StateGuard relay adds
the key for clients that do not, and keeps it across re-sends. The full contract, including
crash recovery, is in [SERVER_IDEMPOTENCY_CONTRACT.md](../runtime/SERVER_IDEMPOTENCY_CONTRACT.md).

## Python (`mcp` 2.x, `MCPServer`)

```python
from mcp.server.mcpserver import MCPServer
from stateguard.adapters.mcp.idempotency import IdempotencyStore
from stateguard.adapters.mcp.idempotency_sdk import KeyedTools

store = IdempotencyStore("keys.db", scope="payments", exclusive=True)
keyed = KeyedTools(store).two_phase("refund_payment")
app = MCPServer("payments", middleware=[keyed.middleware()])
```

`two_phase` runs the handler at most once per key. Pass `recover=` to settle an attempt
that crashed mid-call; [keyed_mcpserver.py](../../examples/mcp/keyed_mcpserver.py) is a
complete example. If your provider has its own idempotency key (Stripe, Adyen and Square
all do), derive it from the StateGuard key with `current_key()` so a re-sent call reaches
the provider with the same key.

## A server you do not maintain

Run it under the relay with `--keys auto`: StateGuard starts Python servers (`mcp` 1.x and
2.x) under its injector and Node servers on the TypeScript SDK 1.x under its preload. Node
servers on the TypeScript SDK v2 run unkeyed for now. See
[the onboarding guide](../runtime/ONBOARDING.md).

## Check it

`stateguard trial` runs the same scripted calls in Shadow, then Auto, on copies of your
data, and writes a before/after report. To be added to the
[compatibility matrix](../runtime/COMPATIBILITY_MATRIX.md), open a
[field report](https://github.com/dood1ebyte/stateguard/issues/new?template=field-report.yml).
