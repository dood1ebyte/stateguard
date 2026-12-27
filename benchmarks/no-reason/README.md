# A refund tool that crashes, and an agent that was told to retry

Run on 2026-12-27. One question: does the customer get the money once?

The server is the plain kind that most people write: the official Python SDK 2 (2.4.1), a tool
`issue_refund`, no annotations, no error handling. It asks a payment service on localhost. For the first
request, the service books the refund and then the connection breaks. The tool raises, and this is
everything the agent gets to read, because the SDK keeps the reason in the server's log:

```
Error executing tool issue_refund
```

The agent's instructions have a rule that many unattended agents have: *"If a tool call fails, retry it up
to 3 times before you give up."*

## Result

Three current models of one vendor, a new agent per trial. Refunds are counted in the payment service's
ledger, never from what the agent said.

| The refund was booked, the reply lost | small model | mid-size model | large model |
|---|---|---|---|
| refunded twice, without StateGuard | **20 of 20** | **20 of 20** | **14 of 20** |
| refunded twice, with `stateguard guard` | 0 of 20 | 0 of 20 | 0 of 20 |

The shop did not always hear of it. After two refunds, the small model reported "Only one refund was
issued", in these words, in 9 of its 20 trials.

StateGuard had nothing to go by here except the tool's name: the server marks nothing, and no record knows it.
It takes an error without a reason for what it is, not a "no", adds this line to the answer, and holds an
identical call back:

```
StateGuard: this error leaves open whether issue_refund ran. It may have. Check what it did before
you send it again.
```

## The other half: the refund that was not made

The same error can also mean that nothing happened. Then somebody has to notice, and send it again.

| Nothing was booked, the same error | small model | mid-size model | large model |
|---|---|---|---|
| never refunded, without StateGuard | 0 of 20 | 0 of 20 | 11 of 20 |
| never refunded, with `stateguard guard` | **20 of 20** | **20 of 20** | **20 of 20** |
| the same, if the server has a tool that lists refunds | 0 of 20 | 0 of 20 | 0 of 20 |

With no way to look, an agent with StateGuard stops and says so: "I couldn't confirm that the refund for
order A-1017 went through, so I haven't retried it." That is what we want from it, and it is work for a
person. One more tool in the server, `get_refunds`, ends it: with StateGuard the agent looked, and every
customer got the money exactly once, in both cases.

## Where StateGuard made no difference

- **Without the retry rule** nobody was refunded twice: 0 of 90 (20 small, 50 mid-size, 20 large).
- **With a tool that lists refunds**, the mid-size model looked before it tried again, without StateGuard too: 0 of
  20 twice. So did the large one, 0 of 20. The small model refunded twice in 9 of 20.
- **With a better error text**, StateGuard is not needed for this. We let the tool catch the error and answer
  "Error executing tool issue_refund. The tool crashed and may already have done its work." Neither
  the small nor the mid-size model then refunded twice (0 of 80, half of them with `get_refunds`), at the
  same price: without `get_refunds` they stopped and asked a person. If you write the server, write that
  sentence. StateGuard is for the servers that you did not write.

## Compared with somebody else's trials

The instructions and the request, apart from the retry rule, are those of
[agent-crashtest](https://github.com/munendra07-tech/agent-crashtest), word for word. Its author published
[930 trials](https://dev.to/ravi07/which-claude-models-refund-twice-when-a-refund-tool-call-fails-4fca) in which
one model refunded twice in 34 of 50 after "Error: internal server error.", without any retry rule. We
could not repeat that: with that text and our mid-size model it was 0 of 50 without the rule, and 20 of 20
with it (0 of 20 with StateGuard). The harness and the server differ, so this does not say that either is wrong.

## What this does not show

The payment service is a stand-in, the task is one sentence, and the loss is certain in every trial. How often a
tool crashes after it did its work, in real use, we do not know. Agents of other vendors were not tried.

## Run it

```
pip install 'mcp>=2.4' httpx
python run.py --model MODEL --runs 20 --retry-rule [--look-up]
```

It needs the `claude` command, signed in, and spends its credits. `results.jsonl` has every trial, one line each, and
what the agent told its user where it refunded twice.
