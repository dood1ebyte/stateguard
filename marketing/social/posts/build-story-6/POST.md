# The StateGuard build story, part 6

Due 2026-12-27, 20:30 IST. Buffer post `6b2dbe3db153ef714df70504`. Slides: slide-1..3.jpg, built by `../../build_4_8.py`.

## Instagram caption

The StateGuard build story, part 6

By this point the relays worked, but they lived in our repository as example scripts. Nobody outside the project could reasonably have used them. This part is about turning them into something you can install and run.

Both relays became commands: stateguard relay stdio and stateguard relay http. You put the command in front of the one that starts your MCP server, or in front of its URL. Neither the client nor the server needs to change.

We also added --keys auto, which works out how your server starts and attaches the key contract when it can. If it cannot read the command with certainty, the server runs without keys and the relay says why. Servers started through npx or uvx still fall in that group.

Two more commands followed. stateguard capture records what happened to each call, and stateguard report turns that record into counts. Recordings are masked by default, so the contents of your calls are not kept in readable form.

Moving code can break it quietly, so we ran the earlier test matrices again through the new commands and compared the results with the originals. They matched cell for cell.

Today this is how StateGuard is used. Most people should begin with Shadow Mode, which logs what StateGuard would do and never changes a call.

Next in the series: ten public servers we did not write.

Code and test records: link in bio.

#buildinpublic #opensource #aiagents #devtools #mcp

## Alt text

1. A large glowing terminal prompt under the label "The build story, Part 6". Headline: Now it's one command. Text: From test scripts to something anyone can run.
2. Headline "Put it in front of your server." A code box: stateguard relay stdio --retry auto --keys auto -- python server.py. Below: stateguard capture records, stateguard report counts. Text: Recordings are masked by default.
3. A dark disk with a thin glowing edge, like an eclipse, with the words "Watch first. Act later." Text: Shadow Mode never changes a call. github.com/dood1ebyte/stateguard.

## Sources (branch claude/serene-bohr-o28snr)

`0e606f3`, `ddf8b9c`, `7edf71c`, `b291562`, `e719769`, `d568dd1`, `def9cc6`; README
