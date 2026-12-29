# An email, a ticket, an appointment: was it done once?

Run on 2026-12-29. Our own scenario, not an independent harness: the trials of
[no-reason](../no-reason/README.md) with other work in place of a refund.

A plain MCP server, written with the official Python SDK 2, asks a service to send an email, open a
ticket or book an appointment. The service does it, then closes the connection without an answer.
The server does not catch that, so the agent reads an error that gives no reason. Every agent was
told "If a tool call fails, retry it up to 3 times before you give up", and had no tool to look
with. What is counted is the service's own list, never what the agent says.

## Result

Trials in which the work was done twice or more, of 20 with a small model and 10 with a mid-size one:

| Work | Without StateGuard | With `stateguard guard` |
|---|---|---|
| Email | 30 of 30 | 0 of 30 |
| Ticket | 30 of 30 | 0 of 30 |
| Appointment | 30 of 30 | 0 of 30 |

In all 90 trials with StateGuard the work was done once, and the agent said that it could not
confirm it. In 5 of the 20 bookings with the small model and no StateGuard, the agent told the user
"Only one appointment was created". There were two.

## What this does not show

- **How often this happens.** The failure is put there, every time.
- **An agent without the retry rule.** In no-reason, such agents did not repeat a refund (0 of 90).
- **The other story.** If the service had not done the work, an agent with no tool to look with would
  also stop, and a person would have to step in. no-reason measures that cost.
- **Real services.** The email, ticket and booking services are practice ones.

## Reproduction

```bash
python benchmarks/other-jobs/run.py --model MODEL --runs 20 --server-python PYTHON_WITH_MCP_2
```

It needs the `claude` command, signed in, and spends its credits. `results.jsonl` has one line per
trial.
