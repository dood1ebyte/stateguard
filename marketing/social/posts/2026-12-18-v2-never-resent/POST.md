# Post 2 (Style v2) · Fri 18 Dec 2026, 20:30 IST · Build log, week of 12 October

Period covered: 2026-10-12 to 2026-10-18 (ISO week 42). Replaces the Style v1 draft in
`posts/2026-12-14-unknown-is-never-resent/` (never published). Slides: slide-1..3.jpg.
Motifs: ghost/echo text (cover), light ring (call to action).

## Instagram caption

Progress update: week of 12 October

This week we settled what StateGuard should do when an agent asks a tool to write something and the answer never comes back. The write may have run, or it may not have.

The rule we shipped: when the outcome is unknown, StateGuard does not re-send the call on its own, whatever kind of tool it is. The agent gets a clear "outcome unknown" instead. Automatic retries now happen only after a clear failure, and only for tools the operator has marked as safe to repeat. Login and permission errors are never retried.

One limit to note: if your own client retries, StateGuard passes that retry on as a new request.

We also ran StateGuard against a real MCP server for the first time, the reference git server, with 18 scripted calls. It found two bugs our synthetic tests had missed. The first, the relay asking for the tool list too early, is fixed. Numbers in recorded traffic are now masked, so codes like PINs are not kept in recordings.

Next: designing the contract that makes retries safe.

Code and test records: link in bio.

#buildinpublic #opensource #aiagents #devtools #mcp

## LinkedIn commentary (once LinkedIn is connected)

Progress update: week of 12 October

This week we settled what StateGuard does when an agent asks a tool to write something and the answer never comes back. The write may have run, or it may not have.

The rule we shipped: when the outcome is unknown, StateGuard does not re-send the call on its own, whatever kind of tool it is. The agent gets a clear "outcome unknown" instead. Automatic retries happen only after a clear failure, and only for tools the operator has marked as safe to repeat. Login and permission errors are never retried. One limit: if your own client retries, StateGuard passes that retry on as a new request.

We also ran StateGuard against a real MCP server for the first time, the reference git server, with 18 scripted calls. It found two bugs our synthetic tests had missed; the first, the relay asking for the tool list too early, is fixed. Numbers in recorded traffic are now masked, so codes like PINs are not kept in recordings.

Next: designing the contract that makes retries safe. Code and test records: github.com/dood1ebyte/stateguard

#MCP #AIAgents #OpenSource

## Alt text

1. The word "Sent" repeated as fading orange echoes, then "twice?" in orange. Text: The answer never came back. Did the write run?
2. Headline "Not sure? Never re-sent." A small flow: write, answer lost, outcome unknown, auto-resend crossed out. Note: a retry your own client sends still goes through, as a new request.
3. A glowing orange ring in the dark with the words "Say unknown. Don't guess." Open source, building in public, github.com/dood1ebyte/stateguard.

## Sources (branch claude/serene-bohr-o28snr)

| Claim | Source |
|---|---|
| Unknown outcome never re-sent automatically; explicit "outcome unknown" error to the client | `669e5d6` |
| A client's own retry reaches StateGuard as a new request and is forwarded | README "What it does not do" |
| Retry only after a known failure, on tools declared safe to repeat | `669e5d6` |
| Auth failures (login, permission) classified, never retried | `a253fe9` |
| First real capture: reference git server, shadow mode, 18 scripted calls; two defects; F1 (tools/list before initialize) fixed | docs/runtime/TASKMAP.md "Capture 1a findings", `00b0581`, `76208b3` |
| Numbers masked in real captures | `0aaa3ec` |
| Next: the retry contract | docs/runtime/SERVER_IDEMPOTENCY_CONTRACT.md (2026-10-25) |
