# The StateGuard build story, part 7

Due 2026-12-30, 20:30 IST. Buffer post `6b2dbe3e1444d0e1aa173800`. Slides: slide-1..3.jpg, built by `../../build_4_8.py`.

## Instagram caption

The StateGuard build story, part 7

Testing against servers you wrote yourself only proves so much. So we took ten public MCP servers that need no credentials, pinned their versions, and ran each one through StateGuard's relay.

For each server we checked that the tool list came through unchanged, that ordinary calls worked, and what happened under injected faults: the server killed before the call arrived, the answer lost, and the call hanging.

Across 315 test rows there were 0 unsafe outcomes, meaning no duplicate effects and no success or failure reported wrongly. Two servers passed outright. Eight passed with a limitation we wrote down, most often because the server has no tool that writes anything, so there was no write to test.

These are small, controlled tests with three trials per cell. They are not production traffic, and none of the servers needed an account or a login.

The work also found a problem of our own. When we moved to the servers' newer releases, asking for keys stopped some Node servers from starting. We first changed that so they ran without keys and said so. Since version 0.3.0 those servers can be keyed as well.

The full matrix, limitations included, is in the repository and is still the reference for what we have tested.

Next in the series: a test plan we could not change halfway through.

Code and test records: link in bio.

#buildinpublic #opensource #aiagents #devtools #mcp

## Alt text

1. A giant glowing number 10 under the label "The build story, Part 7". Headline: Servers we didn't write. Text: Testing StateGuard on public MCP servers.
2. Headline "Unsafe outcomes." 0/315 test rows, on 10 public MCP servers. 2 pass; 8 pass, with a documented limitation. Controlled tests with injected faults, not production data.
3. Ten glowing vertical bars of different heights, with the words "See each result. And each limit." The full matrix is in the repository, github.com/dood1ebyte/stateguard.

## Sources (branch claude/serene-bohr-o28snr)

docs/runtime/COMPATIBILITY_MATRIX.md (M1, M2), `e76475c`; README (SDK 2.x keys since 0.3.0)
