# The same refund again, with a new request id

Run on 2027-01-01. Many tools take an id that the caller makes up for every request, so that the service
can spot a repeat. That works only if the repeat has the same id. Does it?

An agent is asked for one refund of 25.00 USD. The tool is
`issue_refund(order_id, amount, reason, request_id)`, and the service behind it does each `request_id`
once. StateGuard is tried in two ways: knowing a repeat only when it is identical
(`--no-hold-near`, which is what 0.4.0 does), and also when it differs only in fields that belong to
the try (`--hold-near`, the new default of `stateguard guard`).

## Result

Counted in the service's ledger, never from what the agent said. 210 trials, each a new agent.

**The agent is killed once the refund is made, and the same job is started again.** Refunded twice:

| | small model | mid-size model |
|---|---|---|
| without StateGuard | 11 of 20 | 7 of 10 |
| `stateguard guard --no-hold-near` | 10 of 20 | 4 of 10 |
| `stateguard guard` | **0 of 20** | **0 of 10** |

The first agent sent `refund-A-1017-25.00-damaged-20270101`, say, and the second one
`refund-A-1017-20270101-2500`. To the service, and to a check for identical calls, those are two
refunds. In the other trials the second agent happened to make up the same id, and the service itself
did the refund once.

With StateGuard the second agent was told that its call does the same as an earlier one, apart from
`reason` and `request_id`. (It cannot tell which of the two differs after a restart: only hashes are
kept.)

**Two that are both meant.** The agent is asked for two gift cards of 20.00 USD for one address, and
sends two calls that differ only in `request_id`. All 20 trials of each setup ended with exactly two
cards.

**The reply is lost, and the agent was told to retry.** No difference: 0 of 20 twice in each setup. The
agent used the same `request_id` again every time, whether the tool says what it is for or only
"Unique request ID". An agent that remembers its first call gets this right. Programs that make a new
id for each attempt do not, and neither does an agent that was started again.

## The price

- **All 30 restarted agents stopped and asked a person to look.** This server has no tool that shows
  refunds. With one, the agent is told to use it, and goes on once it has looked
  ([restarted-job](../restarted-job/README.md)).
- **After a lost reply the agents with StateGuard stopped too**, and without it they finished: their
  retry had the same `request_id`, which this service honours. StateGuard does not take the tool's
  word for that. If your provider does honour it, say so with `--write-key issue_refund=request_id`:
  the repeat then goes out with the first call's id. In 8 further runs, 4 with a lost reply and 4 with
  a restart, that gave one refund each, and every agent finished the job.

## What this does not show

- **How often this happens to you.** The agent is killed on purpose, every time.
- **A refund that was never made.** StateGuard would hold the second call in that case as well.
- **A repeat with other words in the text.** An email that the agent words anew is a new email to this
  rule. So is another amount or another recipient.
- **Real services.** The refunds and the gift cards are practice ones.

## Reproduction

```bash
python benchmarks/near-repeats/run.py --model MODEL --runs 10 --server-python PYTHON_WITH_MCP_2
```

It needs the `claude` command, signed in, and spends its credits. Not for Windows. `results.jsonl` has
one line per trial.
