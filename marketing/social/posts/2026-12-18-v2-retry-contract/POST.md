# The StateGuard build story, part 3 · planned Fri 18 Dec 2026, 20:30 IST (to be scheduled by the engineering session)

Period covered (internal): the idempotency-contract design, docs dated 2026-10-25/26, first committed in
`8518d03`. Replaces the Style v1 draft in `posts/2026-12-16-idempotency-contract/` (never published).
Slides: slide-1..3.jpg. Motifs: glowing shield (cover), light beam (call to action).

## Instagram caption

The StateGuard build story, part 3

Part 2 ended with a rule: when the answer to a write is lost, StateGuard does not re-send it. That rule is safe, but it leaves the agent stuck, not knowing whether the write ran. A relay on its own cannot find out, and MCP's tools/call carries no idempotency key. Closing this gap needs the server's help.

So we designed a contract for it, carried entirely in MCP's _meta field, so clients and servers that don't use it are unaffected. A server opts in per tool. StateGuard attaches a key to each call and keeps the same key when it re-sends. The server answers with an outcome the agent can tell apart: executed, replayed, in_doubt, rejected_mismatch and a few more. A call answered in_doubt is never run again automatically.

We built the key store, an adapter for the Python MCP SDK and reference servers, tested them with real process crashes, and wrote an adapter for the TypeScript SDK 1.x.

The limits are part of the contract. A server that advertises keys but does not honour them can still run a call twice, and StateGuard cannot check that promise. Node servers on the TypeScript SDK v2 run unkeyed for now.

This contract still shapes StateGuard today: a keyed server answers a re-sent call with its original result instead of running it again.

Next in the series: putting the keys to work.

Code and test records: link in bio.

#buildinpublic #opensource #aiagents #devtools #mcp

## LinkedIn commentary (once LinkedIn is connected)

The StateGuard build story, part 3

Part 2 ended with a rule: when the answer to a write is lost, StateGuard does not re-send it. Safe, but the agent is left not knowing whether the write ran. A relay on its own cannot find out, and MCP's tools/call carries no idempotency key, so closing the gap needs the server's help.

We designed a contract carried entirely in MCP's _meta field, so clients and servers that don't use it are unaffected. A server opts in per tool. StateGuard attaches a key to each call and keeps it on a re-send. The server answers with distinct outcomes: executed, replayed, in_doubt, rejected_mismatch and a few more. An in_doubt call is never run again automatically.

We built the key store, a Python MCP SDK adapter and reference servers, tested them with real process crashes, and wrote a TypeScript SDK 1.x adapter. Limits: a server that advertises keys but does not honour them can still run a call twice, and Node servers on the TypeScript SDK v2 run unkeyed for now.

This contract still shapes StateGuard today: a keyed server answers a re-sent call with its original result instead of running it again.

Next in the series: putting the keys to work. Code and test records: github.com/dood1ebyte/stateguard

#MCP #AIAgents #OpenSource

## Alt text

1. A glowing shield with a key inside, under the label "The build story, Part 3". Headline: Same key. Same answer. Text: A contract that lets a server spot a repeat.
2. Headline "One key per call." A code box: tools/call params._meta, "io.stateguard/idempotencyKey", a resend keeps the same key. Outcome labels: executed, replayed, in_doubt, rejected_mismatch. Text: An in_doubt call is never run again automatically.
3. A beam of orange light falling to the floor, with the words "Send it twice. Run it once." On servers that honour the key. github.com/dood1ebyte/stateguard.

## Sources (branch claude/serene-bohr-o28snr)

| Claim | Source |
|---|---|
| Part 2's rule: unknown outcome never re-sent | `669e5d6` (post 2 sources) |
| A relay alone cannot fix unknown-outcome writes; needs server cooperation | docs/runtime/AUTONOMOUS_RIFR_ENGINEERING.md "Bottom line" |
| tools/call carries no idempotency key | SERVER_IDEMPOTENCY_CONTRACT.md §2 ("MCP has no idempotency key"); README intro |
| Carried in `_meta`; per-tool opt-in; key added by relay, same key on resend | SERVER_IDEMPOTENCY_CONTRACT.md §2 wire table |
| Unmodified clients/servers unaffected | SERVER_IDEMPOTENCY_CONTRACT.md §1 (tests with "an unmodified SDK client"); namespaced `_meta` keys |
| Outcomes executed, replayed, in_doubt, rejected_mismatch and more; in_doubt never re-executed automatically | SERVER_IDEMPOTENCY_CONTRACT.md §2 outcome table |
| Store, Python SDK adapter, reference servers, tested with real process crashes | SERVER_IDEMPOTENCY_CONTRACT.md "What was built" |
| TypeScript adapter for SDK 1.x (1.32.1) | docs/runtime/TYPESCRIPT_IDEMPOTENCY_ADAPTER.md §1 |
| Advertising without honouring can duplicate effects; relay cannot verify | SERVER_IDEMPOTENCY_CONTRACT.md, after the outcome table |
| TS SDK v2 Node servers run unkeyed for now | README "What it does not do" |
| Today: keyed servers return the original result for a re-issued call | README "Keyed servers" bullet |
| Next: keys land (key injection, HTTP relay) | CALENDAR item 4; `6a61f11`, docs/runtime/KEY_INJECTION_AND_HTTP_RELAY.md |
