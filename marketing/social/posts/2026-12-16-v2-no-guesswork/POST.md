# Post 1 (Style v2) · Wed 16 Dec 2026, 20:30 IST · Build log, week of 5 October

Period covered: 2026-10-05 to 2026-10-11 (ISO week 41). Replaces the Style v1 draft in
`posts/2026-12-11-opposite-renames/` (never published). Slides: slide-1..3.jpg. build.py approved as is.

## Instagram caption

AI agents break things quietly. A field gets renamed, max_price turns into min_price, and the call still goes through.

Build log, week of 5 Oct: StateGuard learned to fix a broken tool call only when the evidence is clear, and to flag everything else. In our synthetic tests, 0 of 152 opposite-meaning renames got through.

Building in public. Code: link in bio.

#buildinpublic #aiagents #opensource #devtools #startup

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
