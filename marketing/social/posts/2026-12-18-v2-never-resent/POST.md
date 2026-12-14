# Post 2 (Style v2) · Fri 18 Dec 2026, 20:30 IST · Build log, week of 12 October

Period covered: 2026-10-12 to 2026-10-18 (ISO week 42). Replaces the Style v1 draft in
`posts/2026-12-14-unknown-is-never-resent/` (never published). Slides: slide-1..3.jpg.
Motifs: ghost/echo text (cover), light ring (call to action).

## Instagram caption

Your agent asked a tool to write something. The answer never came back. Did it run?

Build log, week of 12 Oct: StateGuard got one firm rule. If the outcome is unknown, it never re-sends the write on its own. Your agent gets a clear "outcome unknown" instead of a guess. A retry your own client sends still goes through, as a new request.

Building in public. Code: link in bio.

#buildinpublic #aiagents #opensource #devtools #startup

## Alt text

1. The word "Sent" repeated as fading orange echoes, then "twice?" in orange. Text: The answer never came back. Did the write run?
2. Headline "Not sure? Never re-sent." A small flow: write, answer lost, outcome unknown, auto-resend crossed out. Note: a retry your own client sends still goes through, as a new request.
3. A glowing orange ring in the dark with the words "Say unknown. Don't guess." Open source, building in public, github.com/dood1ebyte/stateguard.

## Sources (branch claude/serene-bohr-o28snr)

| Claim | Source |
|---|---|
| Unknown outcome never re-sent automatically; explicit "outcome unknown" error to the client | `669e5d6` |
| A client's own retry reaches StateGuard as a new request and is forwarded | README "What it does not do" |
