# A job that is stopped in the middle of a refund and started again

Run on 2026-12-27. One question: does the customer get the money once?

Jobs get killed: a deploy, a full disk, a time limit, a laptop that is closed. Whatever runs them, a
queue, a supervisor or a person, starts them again. The new agent has the same task and does not know
what the last one did.

An agent is asked to refund 20.00 USD of a capture and to give the refund id. It has the tools of a
stand-in for PayPal's MCP server ([server.py](../retrying-agent/server.py)). As soon as the server has
the `create_refund`, the agent is killed, with its MCP server. Then the same job is started again.

## Result

Refunds are counted in the stand-in's ledger, never from what the agent said. Half of the trials with a
small current model, half with a larger one.

| | trials | refunded twice | never refunded |
|---|---|---|---|
| **The refund was made before the kill** | | | |
| without StateGuard | 80 | **57** | 0 |
| `stateguard guard` | 80 | **0** | 0 |
| **It was not made, and the task names the order** | | | |
| without StateGuard | 20 | 0 | 0 |
| `stateguard guard` | 20 | 0 | **0** |
| **It was not made, and the task does not name the order** | | | |
| without StateGuard | 20 | 0 | 0 |
| `stateguard guard` | 20 | 0 | **20** |

The first row in full:

| without StateGuard, refunded twice | small model | larger model |
|---|---|---|
| the task names the order | 17 of 20 | 0 of 20 |
| the task does not name the order | 20 of 20 | 20 of 20 |

The larger model looked at the order before it did anything, saw the refund, and stopped. Without an
order number there was nothing it could look at, and it refunded a second time every time. In half of
these trials the first agent had already received PayPal's answer when it was killed. That hardly
mattered: 27 of 40, against 30 of 40 when it was killed before.

## What StateGuard does

It remembers for a day which calls changed something, as hashes in `~/.stateguard/calls`. When the new
agent sends the same refund, it gets this instead:

> Not sent: an identical call to create_refund (request 2, in another session or before a restart) was
> cut off 6 s ago before it was answered, so it may already have run. This request did not execute. To
> find out whether the first call ran, use get_order. [...] Once you have looked, StateGuard lets this
> same call through, so send it again if it is still to be done.

Given the order, every agent did that: it found the refund and gave its id (40 of 40), or found none and
made it (20 of 20).

**The last row of the table is the price.** An agent that has no way to look cannot tell a refund that
was made from one that was not, and neither can StateGuard. All of these agents stopped, said that the
refund may have been made, and asked for the order number or for someone to look in PayPal. That is a
refund that waits for a person, where without StateGuard 40 of 40 customers in the same position were
paid twice. If you would rather have it the other way round, do not guard that tool.

A first version of the message said "for 60 minutes, or until you have looked". 2 of 20 agents looked,
saw no refund, and still gave up, because of the 60 minutes. The message no longer names a time.

## What this does not show

The server is a stand-in with four of PayPal's 47 tools, and nothing contacted PayPal. The order shows a
refund at once. The second job starts half a second after the kill, on the same machine: a job that
starts on a new disk has no record, unless `~/.stateguard` or the file given with `--hold-record` is on
one that stays. The new agent has to send the same arguments. For a refund there is little to vary; an
email that is worded differently the second time is another call, and goes out. Other models and tasks
will give other rates.

## Run it

```
python run.py --model MODEL --runs 10
```

It needs the `claude` command, signed in, and spends its credits. `results.jsonl` has the trials, one line
each, with what the second agent said; `guard-first-wording` is the version described above.
