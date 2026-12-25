# Your framework stopped re-sending the refund. Did the refund happen?

Your agent calls `issue_refund`. The server makes the refund, and the reply gets lost. Until recently, several agent frameworks could then send the call again on their own, and the customer was refunded twice.

That is being fixed. On 20 December the Vercel AI SDK [merged a change](https://github.com/vercel/ai/pull/26533) that stops its MCP client from re-sending a tool call that may already have run, unless the tool is marked read-only or idempotent. The pull request shows the same test before and after:

```text
before:  tool result: Refund issued for order 42: 129.99 (refund #2)
         refund executed: 2 time(s)

after:   tool call raised: MCP HTTP Transport Error ... (HTTP 504): Gateway Timeout
         refund executed: 1 time(s)
```

This is the right fix. CrewAI has [a similar one open](https://github.com/crewAIInc/crewAI/pull/8933). But look at the second result again. The customer has their money, and the agent has an error. What should it do now?

## One error, two situations

A lost reply can mean two different things:

1. The refund was made, and the answer never came back.
2. The request never arrived, and no refund was made.

The agent sees the same timeout in both. If it tries again in the first case, the customer is paid twice. If it gives up in the second, the customer is never paid.

Both cases happen. The author of McpOnce [tested this](https://github.com/modelcontextprotocol/modelcontextprotocol/issues/3394) by killing a server at random moments during a call. With a simulated SMS provider that cannot detect repeats, 30 of 40 calls ended as "outcome unknown". In 17 of those 30, nothing had been sent.

The protocol does not settle it either. Since the [2026-07-28 revision](https://modelcontextprotocol.io/specification/2026-07-28/changelog) of MCP, a client whose response stream breaks must re-issue the request with a new request ID. To the server, that looks like a new call.

## See it happen

This test makes a charge, drops the first answer, and lets the client try again once. It takes about a minute, needs Python 3.11 or later, and runs entirely on your machine.

```bash
git clone https://github.com/dood1ebyte/stateguard
cd stateguard/benchmarks/lost-response
python3 -m venv v && v/bin/pip install "sguard[mcp]"
v/bin/python run.py --runs 5 --stateguard "$PWD/v/bin/stateguard" --out /tmp/results.jsonl
```

With nothing in between, we counted two charges in 20 of 20 runs.

## Blocking the repeat is not enough

I maintain StateGuard, an open-source relay that sits between an MCP client and its server. Our first answer was the obvious one: if an identical call arrives while the first may already have run, do not send it. In the test above, that gave one charge in 20 of 20 runs.

Then we ran it through [agent-crashtest](https://github.com/munendra07-tech/agent-crashtest), a test harness written by someone else, which counts refunds in a database. It also covers the case we had not tested: the connection breaking before the refund is made.

Refunds made for one request, by an agent that simply retries (5 trials per cell, every trial the same):

| What went wrong | No protection | Repeat blocked | Repeat sent with the first key |
|---|---|---|---|
| Reply lost after the refund | **2** | 1 | 1 |
| Connection cut before the request arrived | 1 | **0** | 1 |
| Connection cut before the refund was made | 1 | **0** | 1 |

Blocking the repeat fixed the first row and broke the other two. Across both agents in the harness, 20 of 20 trials in those two rows ended with no refund at all. We had turned "maybe twice" into "maybe never".

A relay cannot do better by blocking, because it cannot tell the two situations apart either. Asking the provider "did this refund happen?" helps, but "not found" can also mean "not finished yet".

## Let the provider decide

The last column works because the relay stops trying to decide. It gives the first call an idempotency key and sends any repeat with **the same key**. If the refund was already made, the provider returns it. If it was not, the provider makes it. In that harness, this gave exactly one refund in 30 of 30 trials with network faults.

The key has to stay the same across tries, and this is where real systems slip:

- One team [wrote](https://dev.to/rakesh_kumar_04012c337851/my-ai-agent-refunded-customers-twice-the-idempotency-key-was-there-12le) that nine customers were refunded twice in 14 minutes, with an idempotency key on every refund. The key was built from the tool call ID, so each try got a new one.
- Square's MCP server tells the model that the key must be ["unique for every request"](https://github.com/square/square-mcp-server/issues/31). In a test posted on that issue, 6 of 48 retries sent a new key, and each of those 6 refunded a second time.

A key also needs a provider that honours it. We ran our setup against practice servers that accept a key and ignore it, and [80 of 80 rounds](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/oncecall/README.md) repeated the action.

## What you can do today, without our tool

1. **List your tools that change something.** Refunds, charges, bookings, emails. Everything else is safe to retry.
2. **Mark the safe ones.** Set `readOnlyHint` or `idempotentHint` only where it is true. Some clients now decide whether to retry based on it.
3. **Make one key per action, not per try.** Create it once, store it, and reuse it. Leave tool call IDs, request IDs and timestamps out of it.
4. **Check that your provider honours the key.** Send the same request twice in its test mode and count the results.
5. **Report "unknown" as its own outcome.** A timeout on a refund is not a failure. Tell the model that the refund may have gone through and that it should not try again.
6. **If there is no key, have someone check.** Compare your records with the provider's before anyone retries.

## If you cannot change the client or the server

That is the case StateGuard is for. You put it in front of the server's command and declare which tools change something and which argument carries the key:

```json
{"tools": [{"name": "issue_refund", "effect": "non_idempotent",
            "resend_key": "idempotency_key"}]}
```

```bash
stateguard relay stdio --retry auto --effects effects.json --hold-resends 60 -- <your server command>
```

Its limits matter as much as its results:

- All of the numbers here come from controlled tests with faults we caused on purpose. We have no production figures yet.
- It matches repeats by tool and arguments. Two refunds that are meant to be separate, but look identical and come within the window, are treated as one.
- Without a key that the provider honours, it can only block the repeat, with the cost shown above.
- By default it remembers calls in memory. To survive a restart, it needs a file (`--hold-record`).

If you want to see what it would do before it changes anything, Shadow Mode only watches and writes a log.

The code, the test scripts and every result, including the ones that went badly, are in [the repository](https://github.com/dood1ebyte/stateguard). If you have had a refund, booking or email go out twice, or never, I would like to hear how you found out.

*Written with the help of an AI assistant. Results described as ours come from test runs whose scripts and records are in the repository.*
