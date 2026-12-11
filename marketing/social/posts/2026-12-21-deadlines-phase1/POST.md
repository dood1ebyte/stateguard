# Post: backfill #5 · Build log, week of 9 November

Period covered: 2026-11-09 to 2026-11-15 (ISO week 46, 99 commits). Slides: slide-1..5.jpg.
Slot: the fifth scheduled run after an account is connected (CALENDAR shifts).

## Instagram caption

Build log: week of 9 November.

A deadline exists to recover a call that hangs. It must never turn a slow success into a failure. This week we found it could.

A slow keyed write hit the relay's deadline. The server answered "still running", the relay gave up and told the client the call failed, and the write then went on to succeed. Now, while the server says a keyed call is still running, the relay waits for it. In one controlled cell with a deliberately slow tool (10 s write, 2 s deadline), 12 of 12 slow writes were reported as failures before the fix and 0 of 12 after. That cell shows the bug and the fix; it is not a rate.

With that settled, the HTTP relay got a default: a recoverable call (keyed, a declared read, or one that changes nothing) unanswered after 30 s is sent once more, with the first attempt left open.

We also handled answers that are not valid JSON-RPC. If the call is safe to resend, it is resent. Otherwise the client gets "outcome unknown", because passing the bad answer through made the client report failure for a call that ran.

Overhead on the final Phase 1 code: a running stdio relay adds under 1 ms per call, and a keyed write about 4 to 5 ms for the key store's commit. Controlled measurements, one idle machine, no faults.

Phase 1 closed on 15 November.

github.com/dood1ebyte/stateguard

#MCP #AIAgents #OpenSource #BuildInPublic #DevTools

## LinkedIn commentary

Build log, week of 9 November.

A deadline in a relay exists to recover hung calls. It should never convert a slow success into a reported failure, and this week we found that ours could: a slow keyed write was answered as failed while the server was still running it, and it then succeeded. The relay now waits while the server reports a keyed call as running. In a single controlled cell with a deliberately slow tool, 12 of 12 such writes were misreported before the fix and 0 of 12 after; that demonstrates the bug, not a rate.

The HTTP relay then gained a default 30 s deadline for recoverable calls only, resending once while the first attempt stays open. Answers that are not valid JSON-RPC are resent when that is safe, and otherwise reported as "outcome unknown" rather than surfacing as a false failure.

Measured overhead on the final Phase 1 code: under 1 ms per call for a running stdio relay, about 4 to 5 ms for a keyed write. Controlled, single machine, no faults. Phase 1 closed on 15 November.

github.com/dood1ebyte/stateguard

#MCP #OpenSource #DevTools

## Sources (branch claude/serene-bohr-o28snr)

| Claim | Source |
|---|---|
| Slow keyed write answered failed (-32011) under a deadline; fix: wait while the server says running (D10) | `68b5594` |
| 12/12 before, 0/12 after; notes server, add_note 10 s, deadline 2 s, 12 trials | `18395e8` (E1 evidence) |
| HTTP default `--call-deadline` 30 s for recoverable requests, first attempt left open | `4c2256d`; PHASE1_COMPLETION_REPORT.md "Decision 2" |
| Non-conformant answer resent when safe (D13); otherwise "outcome unknown", shadow passes through (D14); pass-through caused false failure | `279c2a1`, `fccee7c` |
| Overhead: stdio relay +0.41 to +0.88 ms per warm call; keyed write +4.1 to +4.6 ms (P5, final code) | PHASE1_COMPLETION_REPORT.md §9; `8368dfa` |
| Phase 1 complete on 15 Nov | `6e0cc36`; PHASE1_COMPLETION_REPORT.md header |
