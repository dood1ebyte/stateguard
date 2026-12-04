# You broke your agent on purpose. Now protect it.

Fault-injection tools for MCP (CrossTrace, double-take, mcp-chaos, MCP Failure Lab and
others) show what an agent does when a tool runs but its answer is lost. StateGuard is
what you put in front of the server once you have seen it.

## Put StateGuard in the loop

Wrap the server under test the same way your harness launches it:

```bash
stateguard relay stdio --retry auto --effects effects.json \
  --restart 2 --restart-policy after-unknown --audit audit.jsonl \
  -- <the server command your harness starts>
```

Run the same fault schedule with and without the relay, then compare:

- how many times each write ran (from the server's own records, not the client's view);
- what the model was told: a result, a failure, or "outcome unknown";
- `stateguard incidence audit.jsonl` for StateGuard's side of each request.

Over Streamable HTTP, use `stateguard relay http --upstream URL` and point the harness at
the relay's `--listen` address.

## What to expect

- Declared reads and keyed calls are re-sent; nothing else is.
- On an unkeyed server, a lost write ends as "outcome unknown": StateGuard sends it once, and
  the model is not told it failed.
- If the agent or its framework then re-sends the call itself, StateGuard sees a new request
  and forwards it. Your harness will count that duplicate, and it should: the fix is on the
  client side (no automatic retries for writes, or a key the client reuses on every retry).
- On a keyed server, the re-sent call returns the first result.

If your harness finds a case where StateGuard runs a write twice, or reports success or
failure for an unknown outcome, that is a bug we want first:
[open an issue](https://github.com/dood1ebyte/stateguard/issues/new?template=field-report.yml).
