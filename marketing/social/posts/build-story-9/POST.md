# The StateGuard build story, part 9

Due 2027-01-04, 20:30 IST. Slides: slide-1..3.jpg, built by `../../build_9_on.py`.

## Instagram caption

The StateGuard build story, part 9

Until this point, using the relays meant cloning our repository. This part is about version 0.2.0, the first release on PyPI with both relays in it. From then on, anyone with Python could install StateGuard with one command.

The day after, we put the published version in front of a test harness that somebody else had written. It runs payment providers' own MCP toolkits against local stand-ins and counts how often money moves.

StateGuard did not prevent a single duplicate. In 6 of 22 test cells money moved twice, with or without it. Each time, the client had sent the call again itself, and our relay passed that on as a new request. We had listed this as a limit. Seeing it counted by someone else's test made it the next thing to work on.

So we built an option that holds an identical repeat while the first call may already have run. In the rerun, money moved twice in 0 of 22 cells. These are controlled tests on stand-ins, not real payments.

Holding has a cost. If the first call never ran, the action does not happen until someone looks. Where a provider accepts a key, StateGuard can send the repeat on with the first call's key instead.

Running tests that other people wrote, and publishing what they find, is still how we work today.

That brings the story up to today. From here we will post regular progress updates, and notes on how the pieces work.

Code and test records: link in bio.

#buildinpublic #opensource #aiagents #devtools #mcp

## Alt text

1. A glowing outline of a parcel with an orange strip of tape, under the label "The build story, Part 9". Headline: Install it. Then break it. Text: Version 0.2.0, and the first test somebody else wrote.
2. Headline "Money moved twice." 6/22 test cells with version 0.2.0; 0/22 with identical repeats held. Controlled test on local stand-ins, not real payments.
3. A glowing half sun on a dark horizon with the words "That's the story up to today." Progress updates from here, github.com/dood1ebyte/stateguard.

## Sources (main)

- 0.2.0 on PyPI: uploaded 2026-12-16; CHANGELOG "0.2.0" (relays as package commands). 0.1.0 (July) had no relays.
- 6 of 22, 0 of 22, run of 17 December with 0.2.0 from PyPI, rerun of 18 December: `benchmarks/double-take/README.md`; `03a8903`, `afc84ce`, `eade2af`.
- The cost of holding, and keyed repeats: CHANGELOG "0.2.1"; `benchmarks/agent-crashtest`.
