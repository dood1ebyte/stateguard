# Post: 2026-12-11 (Fri) · Build log, week of 5 October

Period covered: 2026-10-05 to 2026-10-11 (ISO week 41). Slides: slide-1..5.jpg (Instagram carousel; LinkedIn multi-image, same order).

## Instagram caption

Build log: week of 5 October.

Models drift against a tool's schema. A parameter gets renamed, a number arrives as a string. This week we taught StateGuard to repair tool-call arguments at the MCP boundary, and to show its evidence for every decision.

The bug we cared about most was a repair that looks right and means the opposite. max_price became min_price. unlock became lock. A fuzzy matcher scores these as near matches, so the call would be sent meaning the reverse of what the model wrote.

The fix is a closed lexical rule: opposite words, negating prefixes, negator words. A match is recorded as a contradiction, and a contradiction can only turn a repair into an escalation. In our synthetic MCP probe, 0 of 152 opposite-meaning renames are forwarded now. Pairs outside the rules can still slip through; a hold-out set found 4, which are now covered.

The same week the relay took shape: it fails open, retries only what the operator declared safe to repeat, treats MCP annotations as hints, and bounds schema $ref expansion so a small tools/list cannot hang it.

All numbers come from controlled tests, not production traffic.

Code and records: github.com/dood1ebyte/stateguard

#MCP #AIAgents #OpenSource #BuildInPublic #Python

## LinkedIn commentary

Build log, week of 5 October.

StateGuard started where models drift: tool-call arguments that do not match the tool's JSON Schema. A renamed parameter, a number sent as a string, a missing default. We built a repair step at the MCP boundary that records its evidence for every decision and escalates when the evidence is not decisive.

The most important bug that week was a repair that looks right and means the opposite: max_price to min_price, unlock to lock. Similarity scoring cannot separate these from real typos. A closed lexical rule now records them as contradictions, which can only turn a repair into an escalation. In our synthetic MCP probe, 0 of 152 opposite-meaning renames are forwarded. The limit is stated in the record: pairs outside the rules can still get through.

The relay also took shape: fail-open in the call path, operator-declared effects (annotations are hints only), retries only for tools declared safe to repeat, and a bound on schema $ref expansion.

Controlled tests, not production data. Records: github.com/dood1ebyte/stateguard

#MCP #AIAgents #OpenSource

## Sources (branch claude/serene-bohr-o28snr)

| Claim | Source |
|---|---|
| Argument repair at the MCP boundary, FORWARD/ESCALATE, explain() output | `655de5d`, `d42e1e5`, README "Tool-call repair" (example `{"loc": "Mumbai", "days": "5"}`) |
| max_price→min_price, last_name→first_name were renamed unsupervised | `2bebd39` |
| unlock→lock, no_cache→cache; opposed_names() lexical rule; contradiction → escalation | `dc67d52` |
| 0/152 probe directions forwarded; hold-out 118 found 4, then covered; residual risk | docs/runtime/TASKMAP.md "M1" (synthetic, VERIFIED) |
| Relay fails open; passthrough kill switch | `384fe2a`, TASKMAP M2 |
| Effects operator-declared, annotations as hints; retry only declared-safe | `ad6f041`, `88a5afa` |
| Result integrity: check, never alter | `b221a53` |
| $ref expansion bound; ~2 KB schema could hang a proxy | `e2b1ae6` |
