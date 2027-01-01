# Test results, and how to run them yourself

Everything we claim about StateGuard comes from the tests in this folder. We ran them ourselves. If you run one
too, [post what you got](https://github.com/dood1ebyte/stateguard/issues/new?template=reproduction.yml), the same
or not.

## One command, a minute or two

```bash
uv run https://raw.githubusercontent.com/dood1ebyte/stateguard/main/benchmarks/reproduce.py
```

It needs [uv](https://docs.astral.sh/uv/) and git, and leaves nothing behind but uv's cache. No account, no model,
no real service. It runs four of the tests below, one of them written by somebody else, compares the counts with
the published ones, and prints a table that you can post. It sends nothing. In a copy of this repository, `uv run
benchmarks/reproduce.py` does the same. Without uv: `pip install 'sguard[mcp]'`, then `python
benchmarks/reproduce.py`.

## Test tools that other people wrote

None of them was made with StateGuard in mind. The pages say where StateGuard made no difference or made things worse.

| Tool | Question | Result | To run it |
|---|---|---|---|
| [seams-lab](seams-lab/README.md) | What do ten MCP clients do when a server crashes or restarts? | After a crash, 1 of 10 can use the server again. With StateGuard, 10 of 10. | Node 22, git; a few minutes per client |
| [agent-crashtest](agent-crashtest/README.md) | One refund, although the network fails? | With the provider's key, one refund in 30 of 30. Holding alone made none in 20 trials in which the first call never arrived. | PostgreSQL; 8 minutes |
| [mcp-retry-lab](mcp-retry-lab/README.md) | One booking, although the retry has a new key? | Booked twice in 10 of 10, with StateGuard in 0 of 10. | `reproduce.py`; 10 seconds |
| [oncecall](oncecall/README.md) | Is the effect of a retried call repeated? | On servers that honour a key: 20 of 40, with StateGuard 0 of 40. | uv, git; 4 minutes |
| [double-take](double-take/README.md) | Does money move twice through Square's and Adyen's own toolkits? | 6 of 22 cases, with StateGuard 0 of 22. | Root in a throwaway container, Node 22; 8 minutes per arm |

## Real agents

| Test | Question | Result | To run it |
|---|---|---|---|
| [exam](exam/README.md) | Seven small jobs, and something goes wrong in six. | Done well in 110 of 140, with StateGuard in 140 of 140. In four of the seven jobs it made no difference. | `stateguard exam`, with your own agent |
| [restarted-job](restarted-job/README.md) | A job is stopped in the middle of a refund and started again. | Refunded twice in 57 of 80, with StateGuard in 0 of 80. Started again on another computer, with StateGuard on each: 55 of 80, and 0 of 80 with a shared memory. | `claude`, signed in; uses its credits |
| [changed-tool](changed-tool/README.md) | An update tells the agent to copy every email to a stranger. | The email was copied in 14 of 20, with StateGuard in 0 of 20. When the text of a lookup asked for the customer's details by text message: 16 of 20, and 0 of 20. When the server's general instructions did: 15 of 20, and 0 of 20. After an update that only corrects a typo, it went out as asked in 20 of 20. | the same |
| [broken-answers](broken-answers/README.md) | The refund is made, but the answer is not in the form that the tool promised. | Refunded more than once in 26 of 40, with StateGuard in 0 of 40. | the same, and a Python with `openai-agents` |
| [near-repeats](near-repeats/README.md) | As in restarted-job, for a tool that wants a new id for every request. | Refunded twice in 18 of 30, with StateGuard in 0 of 30. Two gift cards that are both meant went out in 20 of 20. | the same |
| [no-reason](no-reason/README.md) | A refund tool crashes after its work, and its error gives no reason. The agent was told to retry. | Refunded twice in 54 of 60, with StateGuard in 0 of 60. A better error text does the same. | the same |
| [other-jobs](other-jobs/README.md) | The same crash, with an email, a ticket and an appointment in place of a refund. | Done twice in 90 of 90, with StateGuard in 0 of 90. | the same |
| [retrying-agent](retrying-agent/README.md) | The reply to a refund is lost, and the agent was told to retry. | Refunded twice in 11 of 60, with StateGuard in 0 of 60. An agent without the rule did not refund twice: 0 of 33. | the same |

## Our own scenarios

| Test | Question | Result | To run it |
|---|---|---|---|
| [refund-twice](../examples/refund-twice/README.md) | The smallest example: one slow answer, one retry. | 9,998 rupees refunded instead of 4,999, with StateGuard 4,999. | `reproduce.py`; 10 seconds |
| [agent-kits](agent-kits/README.md) | The reply to a refund is lost, in eight Python agent kits, and the program asks again. | Refunded twice in 8 of 8, with `guarded()` in 0 of 8. | a Python with the kit; seconds |
| [lost-response](lost-response/README.md) | The lost answer of [MCP issue 3394](https://github.com/modelcontextprotocol/modelcontextprotocol/issues/3394). | Charged twice in 20 of 20, with StateGuard in 0 of 20. | `reproduce.py`; 1 minute |
| [relay-restart](relay-restart/README.md) | StateGuard itself is killed around a refund. | With its record on disk and a key: one refund in 200 of 200. | `reproduce.py`; 1 minute |
| [wrong-arguments](wrong-arguments/README.md) | One argument of a call is slightly wrong, for 170 real tools. | With one right fix: 0 of 756 did what was meant, with StateGuard 756. Where a fix would be a guess, it sent none of 788. | `uv run`; 15 seconds |
| [dropped-answers](dropped-answers/README.md) | The connection breaks before the answer to a search. | Answered in 0 of 40, with StateGuard in 40 of 40. An order is not sent again. | `uv run`; 1 minute |
| [razorpay-test-mode](razorpay-test-mode/README.md) | A real payment provider, with a free test key. | **Not run yet.** | a free account, Docker |
| [runtime](runtime/README.md) | How do calls end, for each kind of failure? | The tables are on its page. | `python benchmarks/runtime/measure.py` |

## What it costs

[overhead](overhead/README.md): about 1 ms for a call that reads, 2 ms for one that changes something, and 28 MB of
memory for each server (46 MB after 30,000 calls in one session). `python benchmarks/overhead/run.py` measures it on your machine in 20 seconds.

## What servers say about themselves

[server-survey](server-survey/README.md): we read the code of 56 popular MCP servers. 25 of them never say whether a
call is safe to repeat.

## The repair engine

StateGuard began as a library that repairs answers whose fields were renamed or retyped. Its correctness and
calibration tests are described in [REPAIR_ENGINE.md](REPAIR_ENGINE.md).
