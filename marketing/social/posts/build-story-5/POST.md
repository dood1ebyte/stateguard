# The StateGuard build story, part 5

Due 2026-12-26, 20:30 IST. Buffer post `6b2dbe3b1444d0e1aa1737fc`. Slides: slide-1..3.jpg, built by `../../build_4_8.py`.

## Instagram caption

The StateGuard build story, part 5

A deadline exists to rescue a call that hangs. It should never turn a slow success into a failure. We found that ours could.

A slow write with a key reached the relay's deadline. The relay checked, and the server answered that the call was still running. The relay then gave up and reported a failure, and the write went on to succeed. An agent told that would reasonably try again.

The fix is simple to state: while the server says a keyed call is still running, the relay waits for it. In one controlled test with a deliberately slow tool, 12 of 12 slow writes were reported as failures before the change and 0 of 12 after. That shows one bug and its fix. It is not a failure rate.

With that settled, the HTTP relay got a default deadline of 30 seconds. It applies only to calls that are safe to repeat.

We also looked at answers that arrive but are not valid protocol messages. If the call is safe to repeat, it is sent again. If not, the agent is told the outcome is unknown, because the call may have run.

On cost, the stdio relay adds under 1 ms per call in our tests, and a keyed write about 4 to 5 ms. Those figures come from one machine with no faults.

The same deadline rule runs in StateGuard today.

Next in the series: turning test scripts into one command.

Code and test records: link in bio.

#buildinpublic #opensource #aiagents #devtools #mcp

## Alt text

1. A glowing clock face under the label "The build story, Part 5". Headline: Slow is not failed. Text: A deadline should rescue a stuck call, not misreport a slow one.
2. Headline "Slow writes called failures." 12/12 before the fix, 0/12 after the fix, in the same test cell. Controlled tests with injected faults, not production data.
3. Three glowing dots fading from left to right, with the words "Still running? Then wait." Open source, building in public, github.com/dood1ebyte/stateguard.

## Sources (branch claude/serene-bohr-o28snr)

`68b5594`, `18395e8` (12/12 to 0/12, one controlled cell), `4c2256d`, `279c2a1`, `fccee7c`; PHASE2_COMPLETION_REPORT.md §7 (overhead)
