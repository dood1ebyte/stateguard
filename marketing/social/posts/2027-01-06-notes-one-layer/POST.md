# Notes: what StateGuard does today, and where it is going

Scheduled for 2027-01-06, 20:30 IST (Buffer `6b3640ab897ea29066093f51`). Slides: slide-1..3.jpg, built by `../../build_9_on.py`.
The founder asked for it (31 December): show the whole product and the vision, not only the double refund.

## Instagram caption

Notes: what StateGuard does today, and where it is going

Many of our posts have followed one example: a refund that is paid twice because a reply got lost. It is one part of what StateGuard does.

AI agents work by calling tools. They pay, book, send and deploy. StateGuard sits between the agent and those tools, and puts four things right there. It holds a repeat when the first call may already have run. It repairs a call that is slightly wrong, such as a misspelt field or a number sent as text. It starts a crashed server again, so that the agent can go on. And it shows what changed when a tool's instructions are rewritten.

In our controlled tests, all 756 wrong calls that had one right fix were repaired as they were meant. After a server crash, 10 of 10 clients could go on, against 1 of 10 without StateGuard. The faults were put in on purpose, so these are not production results.

Where we want to take it: a layer that every action of an agent goes through, and a record that shows which agents can be trusted with which jobs. That part is a plan, not a feature. Today the record is a log on your own machine.

Next: a progress update on Friday, then what a timeout does not tell an agent.

Code and test records: link in bio.

#buildinpublic #opensource #aiagents #devtools #mcp

## Alt text

1. Four faint lines reach a glowing upright bar and leave it as bright orange lines, under the label "Notes". Headline: One layer for every action. Text: What StateGuard does today, and where it is going.
2. Headline "Four things it does today." Four cards: Stops repeats, one payment, one email, one booking. Repairs wrong calls, a misspelt field, a number sent as text. Restarts crashed servers, the agent can go on using them. Shows what changed, when a tool rewrites its instructions.
3. A bright doorway in a dark room. Headline: Agents you can trust. Text: Where we want to go: a record that shows which agent can be trusted with which job. A plan, not a feature yet. github.com/dood1ebyte/stateguard.

## Sources (main)

- Repeats held, calls repaired, servers restarted, changed tools shown: README; CHANGELOG "0.4.0".
- 756 of 756: `benchmarks/wrong-arguments/README.md`. 1 of 10 and 10 of 10: `benchmarks/seams-lab/README.md`.
- The local log: README, "What it did for you".
- The plan: README, "Where this is going".
