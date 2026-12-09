# Post: backfill #4 · Build log, week of 2 November

Period covered: 2026-11-02 to 2026-11-08 (ISO week 45, 41 commits). Slides: slide-1..5.jpg.
Slot: the fourth scheduled run after an account is connected (CALENDAR shifts).

## Instagram caption

Build log: week of 2 November.

The idempotency-key contract went into git this week. That left two gaps.

First, a Python MCP server could only get keys if someone edited its code. Now StateGuard can start an unmodified Python server (mcp 1.x or 2.x) with the key contract attached at startup, the same way the TypeScript preload already worked. The relay sends a key, a resend keeps the same key, and the server replays the recorded result instead of running the write again.

Second, servers over Streamable HTTP had no coverage at all. The new HTTP relay sends a request again only when it never reached the server, reopens a session the server lost by replaying the client's handshake, and resumes a cut response stream with Last-Event-ID where the server numbers its events. Anything else uncertain is answered "outcome unknown".

Testing it found a race: the relay reused an idle connection the server was just closing. The request was lost unread, and from the outside it looked exactly like a crash after execution. The fix keeps idle connections for less time than the server does.

One narrow addition: a server's internal error is retried once, only for a keyed call or a tool declared safe to repeat, because an internal error may come after the effect.

github.com/dood1ebyte/stateguard

#MCP #AIAgents #OpenSource #Python #BuildInPublic

## LinkedIn commentary

Build log, week of 2 November.

StateGuard's idempotency-key contract landed in git, which exposed two gaps. Python MCP servers could only adopt keys through code changes, and servers using Streamable HTTP had no coverage.

For the first, StateGuard can now start an unmodified Python server (mcp 1.x or 2.x) with the key contract attached at startup, matching the existing TypeScript preload. A resend carries the same key, so the server returns its recorded result instead of executing the write twice.

For the second, a new HTTP relay applies the same outcome rules: resend only what never reached the server, reopen a lost session by replaying the handshake, resume a cut stream with Last-Event-ID, and answer anything else uncertain as "outcome unknown".

Testing surfaced a connection-pool race: reusing an idle connection the server was closing lost the request unread, indistinguishable from a crash after execution. The relay now keeps idle connections for less time than the server's keep-alive.

github.com/dood1ebyte/stateguard

#MCP #OpenSource #DevTools

## Sources (branch claude/serene-bohr-o28snr)

| Claim | Source |
|---|---|
| Contract committed this week | `8518d03` (2026-11-02) |
| Two gaps: Python keys needed code changes; HTTP uncovered | docs/runtime/KEY_INJECTION_AND_HTTP_RELAY.md §2 |
| Injector: unmodified mcp 1.x/2.x server, contract at startup, same as TS preload | `6a61f11` |
| HTTP relay rules: resend never-reached, reopen lost session with handshake replayed, resume with Last-Event-ID | `6a61f11`; src/stateguard/relay/http.py docstring |
| Stale pooled connection race; lost unread looks like crash after execution; idle timeout below keep-alive | `8de3735`, `ccfa201`, `cbb396a` (S1 evidence, synthetic) |
| `--pool-idle-timeout` flag (default 1) in today's CLI | src/stateguard/relay/http.py (`--pool-idle-timeout`) |
| -32603 retried once only for keyed or declared read_only/idempotent; otherwise delivered; other JSON-RPC errors never retried | `a8ed63d`, `1852365` |
| Not used: S1's before/after counts (13/60 → 0/60), to avoid a failure-reduction figure | `cbb396a` |
