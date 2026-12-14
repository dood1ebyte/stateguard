# The StateGuard build story, part 1 · due Wed 16 Dec 2026, 20:30 IST

Period covered: 2026-10-05 to 2026-10-11 (ISO week 41). Replaces the Style v1 draft in
`posts/2026-12-11-opposite-renames/` (never published). Slides: slide-1..3.jpg. build.py approved as is.

## Instagram caption

The StateGuard build story, part 1

Before we start posting regular progress here, we're going back to the beginning to show how StateGuard got to where it is today, one step at a time.

It started with a common way AI agents fail: the model sends a tool call whose arguments don't match the tool's schema, such as a renamed field or a number sent as text. We built a repair step at the MCP boundary that fixes these calls and records the evidence for every decision. When the evidence isn't clear, it flags the call instead of guessing.

The hardest case was a rename that looks right but means the opposite: max_price becoming min_price, or unlock becoming lock. A similarity score can't tell these apart from typos, so we added a rule that treats them as contradictions, and a contradiction is always flagged, never repaired. In our synthetic tests, 0 of 152 of these renames got through. Pairs the rule doesn't cover can still slip past, and that limit is written down in the test records.

Around the same time we started the relay that sits between an agent and its tools. It fails open, and it only retries calls the operator has declared safe to repeat. Not guessing is still the rule StateGuard is built on today.

Next in the series: what to do when a tool's answer never comes back.

Code and test records: link in bio.

#buildinpublic #opensource #aiagents #devtools #mcp

## LinkedIn commentary (once LinkedIn is connected)

The StateGuard build story, part 1

Before we start posting regular progress here, we're going back to the beginning to show how StateGuard got to where it is today, one step at a time.

It started with a common way AI agents fail: the model sends a tool call whose arguments don't match the tool's schema, such as a renamed field or a number sent as text. We built a repair step at the MCP boundary that fixes these calls and records the evidence for every decision. When the evidence isn't clear, it flags the call instead of guessing.

The hardest case was a rename that looks right but means the opposite: max_price becoming min_price, or unlock becoming lock. A similarity score can't tell these apart from typos, so we added a rule that treats them as contradictions, and a contradiction is always flagged, never repaired. In our synthetic tests, 0 of 152 of these renames got through. Pairs the rule doesn't cover can still slip past, and that limit is written down in the test records.

Around the same time we started the relay that sits between an agent and its tools. It fails open, and it only retries calls the operator has declared safe to repeat. Not guessing is still the rule StateGuard is built on today.

Next in the series: what to do when a tool's answer never comes back.

Code and test records: github.com/dood1ebyte/stateguard

#MCP #AIAgents #OpenSource

## Alt text

1. A glowing white disk on an orange glow with the words "No guesswork" across it. Text: When an AI agent's tool call breaks, StateGuard fixes it only when the evidence is clear.
2. Headline "Looks right. Means the opposite." with examples max_price to min_price and unlock to lock, and a large "0/152": opposite-meaning renames let through after this week's fix. Synthetic test, not production data.
3. A lit doorway in the dark with the words "Fix it. Or flag it." Open source, building in public, github.com/dood1ebyte/stateguard.

## Sources (branch claude/serene-bohr-o28snr)

| Claim | Source |
|---|---|
| Renamed field passed through before the fix (max_price→min_price renamed unsupervised) | `2bebd39` |
| Fix only when the evidence is decisive, otherwise escalate (flag) | `655de5d`, `d42e1e5`, README "Tool-call repair" |
| unlock→lock; contradiction turns a repair into an escalation | `dc67d52` |
| 0 of 152 opposite-meaning renames forwarded, synthetic probe | docs/runtime/TASKMAP.md "M1" (synthetic, VERIFIED) |
| Schema mismatches: renamed field, number sent as a string; repair at the MCP boundary with evidence | `655de5d`, `d42e1e5`, README "Tool-call repair" |
| Limit: pairs outside the rule can slip past (hold-out found 4, then covered); written in the records | docs/runtime/TASKMAP.md "M1" |
| Relay fails open | `384fe2a`, TASKMAP M2 |
| Annotations as hints; retry only declared-safe | `ad6f041`, `88a5afa` |
| "Not guessing" still the rule today: unclear evidence escalates, never repairs | README "Tool-call repair" |
