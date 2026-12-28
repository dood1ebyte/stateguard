# The StateGuard build story, part 8

Due 2027-01-01, 20:30 IST. Buffer post `6b2dbe406a8dfd2bf7923069`. Slides: slide-1..3.jpg, built by `../../build_4_8.py`.

## Instagram caption

The StateGuard build story, part 8

It is easy to keep testing until the numbers look good. To avoid that, we wrote down the whole plan first: the workloads, the fault rates, the number of runs and what would count as a pass. We committed it to the repository before the first run.

The first round failed. In two of the 27 StateGuard runs, at the highest fault rate, the safety check did not pass. One was a real defect: the HTTP relay could tell the client a call was "not sent" after an earlier attempt whose outcome was unknown. The other we traced to our own test client losing an answer the relay had sent.

We fixed both, left the plan unchanged, and ran everything again from the start. In the second round there were 0 safety violations in 27 StateGuard runs. A plain client under the same injected faults had 292 across its 27 runs.

Safe does not mean every call succeeds. At the higher fault rates many calls still ended as "outcome unknown", and in some settings StateGuard completed no more calls than the plain client did. These are controlled tests, not production results.

Both rounds, including the failed one, are published in the repository. That is still how we report results today.

Next in the series: the first release with the relays, and a test somebody else wrote.

Code and test records: link in bio.

#buildinpublic #opensource #aiagents #devtools #mcp

## Alt text

1. A glowing padlock under the label "The build story, Part 8". Headline: Rules first. Then the test. Text: We fixed the pass marks before the first run.
2. Headline "Safety violations." 292 in 27 runs of a plain client; 0 in 27 StateGuard runs, on the fixed code. Controlled tests with injected faults, not production data.
3. A glowing circular arrow with the words "Failed. Fixed. Ran it all again." Both rounds are published, github.com/dood1ebyte/stateguard.

## Sources (branch claude/serene-bohr-o28snr)

`89c8479`, `44b9e54`, `154bec3`; PHASE2_COMPLETION_REPORT.md §3 and §6 (292 = 61 + 223 + 8)
