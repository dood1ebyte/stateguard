# Notes: what a timeout does not tell an agent

Due 2027-01-06, 20:30 IST. Slides: slide-1..3.jpg, built by `../../build_9_on.py`.

## Instagram caption

Notes: what a timeout does not tell an agent

An agent asks a tool to make a refund, and no answer comes back. That is easy to read as a failure. It is not one. Two different things look the same from the outside. Either the refund was made and the reply was lost, or the request never arrived and nothing happened.

Trying again is right in the second case, and pays the customer twice in the first. Giving up is right in the first, and leaves the customer unpaid in the second.

StateGuard sits between the agent and the tool. If the call only reads, it can ask again, because a repeat changes nothing. If the provider accepts an idempotency key, a repeat can go out with the first call's key, so the provider recognises it. If neither is true, the agent is told that the outcome is unknown, and an identical repeat can be held.

What it cannot do is say which of the two happened when the provider has no key and no way to look the action up. That still needs a person, or the provider's own records.

You can see this on your own machine. The repository has a demo with a scripted agent and a practice refund server. One refund of Rs 4999 is paid twice without StateGuard, and once with it.

Next: how a slightly wrong call is repaired, and when it is not.

Code and test records: link in bio.

#buildinpublic #opensource #aiagents #devtools #mcp

## Alt text

1. A large glowing question mark under the label "Notes". Headline: No reply is not a failure. Text: What a timeout does not tell an agent.
2. Headline "One timeout. Two stories." Two cards: 1, Refund made, reply lost. 2, Request lost, no refund. Text: The agent sees the same thing in both.
3. "Rs 9998" crossed out above a glowing "Rs 4999", with the words "One refund. Paid once." A demo you can run, with a practice server. Synthetic demo, not real payments. github.com/dood1ebyte/stateguard.

## Sources (main)

- The two situations, and what each choice does: `docs/articles/did-the-refund-happen.md`.
- Reads asked again, keyed repeats, held repeats, unknown outcomes: README; CHANGELOG "0.2.1" and "0.3.0".
- The demo and its two totals: `examples/refund-twice/README.md`.
