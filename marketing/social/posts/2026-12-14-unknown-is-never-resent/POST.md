# Post: 2026-12-14 (Mon) · Build log, week of 12 October

Period covered: 2026-10-12 to 2026-10-18 (ISO week 42). Slides: slide-1..5.jpg.

## Instagram caption

Build log: week of 12 October.

Your agent called a write tool. The answer never came back. Did it run?

This week StateGuard got one firm rule: an unknown outcome is never re-sent automatically. The client gets an explicit "outcome unknown" error instead of a false success or a false failure. A resend could run the write twice.

What can still be retried: a tool error the server actually answered, on a tool the operator declared safe to repeat, within a one-retry budget. Auth failures are classified and never retried. Undeclared tools are never retried.

(Later, a declared read or a write the server deduplicates by key became safe to resend. Any other uncertain write still never is.)

We also ran the relay against a real MCP server for the first time: the official git reference server, in shadow mode, 18 scripted calls. It found a bug synthetic tests had missed: the relay listed tools before the session's initialize. Fixed the same day.

Real captures are masked by default. Every number is reduced to sign and order of magnitude, so a PIN or one-time code never reaches a capture file.

github.com/dood1ebyte/stateguard

#MCP #AIAgents #OpenSource #BuildInPublic #DevTools

## LinkedIn commentary

Build log, week of 12 October.

When an MCP tool call's answer is lost, the client cannot know whether the write happened. Resending risks a second charge, booking or message. This week StateGuard adopted a firm rule: an unknown outcome is never re-sent automatically. The client receives an explicit "outcome unknown" error, not a guess. Automatic retry stays only for a known failure on a tool the operator declared safe to repeat. Authentication failures are classified and never retried. (Later work allowed resending declared reads and keyed writes; any other uncertain write still is never resent.)

We also took the relay to a real server for the first time, the official git reference server, in shadow mode with 18 scripted calls. It surfaced a lifecycle bug that synthetic data had not: the relay requested the tool list before the session's initialize. The fix learns the session's protocol era from the server's own answers.

Captures of real traffic are masked by default, numbers included, so one-time codes never reach a file.

github.com/dood1ebyte/stateguard

#MCP #AIAgents #OpenSource

## Sources (branch claude/serene-bohr-o28snr)

| Claim | Source |
|---|---|
| Unknown outcome never re-sent, whatever the effect; retry only a known tool error on declared-safe tools, one-retry budget | `669e5d6` |
| Later: declared reads re-read; keyed writes resent | docs/runtime/AUTONOMOUS_RIFR_ENGINEERING.md §4 (2026-10-25); README "Auto Mode" |
| Auth failures classified (401/403, OAuth codes), never retried | `a253fe9`, CHANGELOG "Auth-failure classification (T11)" |
| Tools default to unknown effect | `ad6f041` |
| First real capture: mcp-server-git, shadow, 18 scripted calls; tools/list before initialize; fix | docs/runtime/TASKMAP.md "Capture 1a findings", `00b0581`, `76208b3` |
| Number masking 482913 → 100000 for real captures | `0aaa3ec`, CHANGELOG "Real MCP capture in shadow mode" |
