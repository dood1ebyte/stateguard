# The StateGuard build story, part 4

Due 2026-12-25, 20:30 IST. Buffer post `6b2dbe383b7750b7ea5a0509`. Slides: slide-1..3.jpg, built by `../../build_4_8.py`.

## Instagram caption

The StateGuard build story, part 4

Part 3 was about the contract: every call carries a key, so a server can recognise a repeat and answer with the original result. This part is about getting that contract into servers people already run.

The first gap was Python. A Python MCP server could only use keys if someone edited its code. We built a way to start an unmodified Python server with the contract attached at startup. A re-sent call keeps the same key, and the server returns the recorded result instead of running the write again.

The second gap was HTTP. Until then our relay only spoke stdio, so servers reached over Streamable HTTP had no cover at all. We built a second relay for them with the same rule: re-send only when it is safe, and otherwise say the outcome is unknown.

Testing the HTTP relay turned up a race. It could reuse an idle connection at the moment the server was closing it. The request was lost without being read, and from the outside that looked the same as a crash after the write had run. The relay now drops idle connections sooner than common servers do.

One limit remains. If a server crashes after the write but before it records the key, the result is still reported as unknown.

Both relays are still the core of StateGuard today.

Next in the series: what a deadline should and should not do.

Code and test records: link in bio.

#buildinpublic #opensource #aiagents #devtools #mcp

## Alt text

1. A glowing letter C with an orange key inside it, under the label "The build story, Part 4". Headline: Add the key. Not the code. Text: Safe retries for a Python server nobody had to edit.
2. Headline "Lost unread. Looked like a crash." A small flow: idle connection, server closing it; request sent, never read; did it run? Text: The fix: let go of an idle connection before the server does.
3. Two lit doorways labelled stdio and HTTP, with the words "Two ways in. One rule." Text: Not sure it ran? Say so. github.com/dood1ebyte/stateguard.

## Sources (branch claude/serene-bohr-o28snr)

`8518d03`, `6a61f11`, `8de3735`; docs/runtime/KEY_INJECTION_AND_HTTP_RELAY.md §2, §3, §5; README
