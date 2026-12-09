# Post: 2026-12-16 (Wed) · Build log, 19 October – 1 November

Period covered: 2026-10-19 to 2026-11-01 (ISO weeks 43–44; no commits on the branch). The work is recorded in docs dated 2026-10-25 and 2026-10-26, committed on 2026-11-02. Slides: slide-1..5.jpg.

## Instagram caption

Build log: 19 October to 1 November.

Two quiet weeks in git: no commits landed. The work was written up on 25 and 26 October and committed on 2 November. This is what it was.

We had hit a wall. A relay alone cannot tell whether a lost write ran, so those calls correctly stay "outcome unknown". Correct, but the agent is still stuck. MCP's tools/call carries no idempotency key, so closing the gap needs the server's cooperation.

So we wrote a contract. A server opts in per tool through _meta. The relay attaches a key to each call and keeps the same key on a resend. The server answers with an outcome the client can tell apart: executed, replayed, recovered, in_doubt, rejected_mismatch and a few more. in_doubt is never re-executed automatically.

We built the store, a Python MCP SDK adapter, reference servers and a TypeScript adapter for SDK 1.x, and tested them with real process crashes.

Limits, stated plainly: a server that advertises keys and does not honour them can still duplicate effects, and Node servers on the TypeScript SDK v2 still run unkeyed today.

github.com/dood1ebyte/stateguard

#MCP #AIAgents #OpenSource #TypeScript #Python

## LinkedIn commentary

Build log, 19 October to 1 November.

No commits landed in these two weeks; the design work was written up on 25 and 26 October and committed on 2 November.

The problem: a relay between an MCP client and server cannot know whether a write whose answer was lost actually ran. StateGuard reports those calls as "outcome unknown", which is correct but leaves the agent stuck. MCP's tools/call has no idempotency key, so the fix needs the server.

We wrote an idempotency-key contract carried entirely in _meta, so unmodified clients and servers are unaffected. A server opts in per tool. The relay sends a key and reuses it on a resend. The server answers with distinct outcomes: executed, replayed, recovered, in_doubt, rejected_mismatch and others. An in_doubt call is never re-executed automatically.

The store, a Python MCP SDK adapter, reference servers and a TypeScript SDK 1.x adapter were built and tested with real process crashes. Limits: a server that advertises keys but does not honour them can still duplicate effects, and Node servers on the TypeScript SDK v2 run unkeyed today.

github.com/dood1ebyte/stateguard

#MCP #OpenSource #DevTools

## Sources (branch claude/serene-bohr-o28snr)

| Claim | Source |
|---|---|
| 0 commits in ISO weeks 43–44 | `git log --since=2026-10-19 --until=2026-11-02 origin/claude/serene-bohr-o28snr` (empty) |
| Written up 25–26 Oct, committed 2 Nov | doc titles of AUTONOMOUS_RIFR_ENGINEERING.md (2026-10-25), SERVER_IDEMPOTENCY_CONTRACT.md (2026-10-25), TYPESCRIPT_IDEMPOTENCY_ADAPTER.md (2026-10-26); first commit `8518d03` (2026-11-02) |
| A relay cannot fix unknown-outcome writes without server cooperation | AUTONOMOUS_RIFR_ENGINEERING.md "Bottom line" |
| tools/call carries no idempotency key | SERVER_IDEMPOTENCY_CONTRACT.md §2; README intro |
| Wire names and outcomes; in_doubt never re-executed | SERVER_IDEMPOTENCY_CONTRACT.md §2 tables |
| Built: store, Python SDK adapter, reference servers, tested with real crashes | SERVER_IDEMPOTENCY_CONTRACT.md §1 |
| TypeScript adapter for SDK 1.x (1.32.1) | TYPESCRIPT_IDEMPOTENCY_ADAPTER.md §1 |
| Advertising without honouring can duplicate effects | SERVER_IDEMPOTENCY_CONTRACT.md, after the outcome table |
| TS SDK v2 servers run unkeyed today | README "What it does not do" |
