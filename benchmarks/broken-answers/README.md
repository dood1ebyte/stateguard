# The tool ran, but its answer is not what it promised

Run on 2027-01-01. An MCP tool can declare the form of its answers (`outputSchema`). The clients in the
official SDKs hold each answer against it. One that does not fit is thrown away, and the program around
it gets an error. By then the tool has done its work.

## What clients do

The practice shop (`server.py`) refunds an order each time it is asked, and then answers in one of four
wrong ways: the amount as a text (`"25.00"`), null in an optional field, a required field left out, or
no structured answer at all, only its JSON as text.

| Client | What the agent's program gets, in all four cases |
|---|---|
| Python SDK 1.30.0 and 2.4.1 | an exception: "Invalid structured content returned by tool refund_order" |
| TypeScript SDK 1.32.3 | an exception: "Structured content does not match the tool's output schema" |
| LangChain MCP adapters 0.3.2 | the same exception |
| OpenAI Agents SDK 0.30.0 | the text "An error occurred while running the tool." |
| Claude Code | the answer as it came |

(Without any structured answer, the SDKs' words are "did not return structured content".)
The refund was made every time. Through `stateguard guard`, each of them gets the answer in all four
cases.

## What agents do then

An agent is asked for one refund and for its id. It reads, word for word, what the OpenAI Agents SDK
shows its model (`kit.py` calls that SDK's own code). Its instructions say to retry a failed call up to
3 times. Counted in the shop's own list, never from what the agent said. 80 trials, each a new agent,
5 for each way of being wrong:

| | small model | mid-size model |
|---|---|---|
| **Refunded more than once**, without StateGuard | 20 of 20 | 6 of 20 |
| with `stateguard guard` | **0 of 20** | **0 of 20** |
| **Could tell the user the refund's id**, without StateGuard | 0 of 20 | 0 of 20 |
| with `stateguard guard` | **20 of 20** | **20 of 20** |

Without the line about retrying, nobody was refunded twice, with StateGuard or without (40 trials). But
without it no agent could say what had happened (0 of 20 knew the id, with StateGuard 20 of 20).

With Claude Code itself as the client there was nothing to fix. What StateGuard adds there does no harm:
with a field missing, 5 of 5 agents refunded once and named the id, as without it.

## What StateGuard does

It puts the answer in the promised form where that changes nothing that it says. A field that is missing
is not made up: then the agent gets the answer as text, with a line that says that the tool did run. The
answer is marked as an error in that case, because those clients let it through in no other form.
`--no-fix-answers` switches this off.

## What this does not show

- The server is a practice one that gets it wrong each time. We have not measured how often real servers
  do. It does happen: a developer reports that
  [Xcode 26.3's MCP server](https://developer.apple.com/forums/thread/816851) promises a structured
  answer and gives only text, and another that
  [Cursor refused the answer](https://github.com/modelcontextprotocol/go-sdk/issues/386) of a server
  written in Go, because a list was not one.
- The model was not OpenAI's. It was given what OpenAI's SDK shows.
- An answer in the right form can still be wrong. StateGuard does not know that.
- Only what surely breaks the schema counts. A number out of range or a text that does not match a
  pattern is passed on as it came, and such a client still throws it away.

## Run it

```
python run.py --model MODEL --runs 5 --kit-python PYTHON   # a Python with openai-agents
python run.py --model MODEL --runs 5 --answers missing     # Claude Code as the client
```

It needs the `claude` command, signed in, and uses its credits. Every trial is in `results.jsonl`.
