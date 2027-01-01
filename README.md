# StateGuard

> The reliability layer between AI agents and their tools. StateGuard sits in front of the MCP servers
> your agent uses. It stops repeated actions, repairs wrong calls, brings crashed servers back, and
> pauses a tool that changed until you have read it. One command adds it to Claude Code, Cursor, Codex and others.

[![CI](https://github.com/dood1ebyte/stateguard/actions/workflows/ci.yml/badge.svg)](https://github.com/dood1ebyte/stateguard/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://github.com/dood1ebyte/stateguard/blob/main/LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://github.com/dood1ebyte/stateguard/blob/main/pyproject.toml)

An AI agent is only as dependable as its tool calls, and they go wrong in more than one way:

| What goes wrong | What StateGuard does | In our tests, without and with it |
|---|---|---|
| The reply gets lost, and the agent pays, emails or books again | Holds the repeat, and tells the agent to check first | [Done twice](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/other-jobs/README.md): 90 of 90, then 0 of 90 |
| A job is stopped halfway and started again | Tells the new run what the last one already did | [Refunded twice](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/restarted-job/README.md): 57 of 80, then 0 of 80 |
| The agent gets a call slightly wrong | Fixes names, types and spellings against the tool's schema, and never guesses | [Ran as meant](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/wrong-arguments/README.md): 0 of 756, then 756 of 756 |
| The connection breaks before a search answers | Asks again, because reading twice changes nothing | [Got the answer](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/dropped-answers/README.md): 0 of 40, then 40 of 40 |
| A tool's answer breaks its own promise, and the agent's program throws it away | Puts it in the promised form, or says that the tool did run | [Refunded more than once](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/broken-answers/README.md): 26 of 40, then 0 of 40 |
| A server crashes | Starts it again, and says which call was cut off | [Clients that could go on](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/seams-lab/README.md): 1 of 10, then 10 of 10 |
| A tool's instructions change overnight | Pauses the tool until you have read the old text and the new | [Customer emails copied to a stranger](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/changed-tool/README.md): 14 of 20, then 0 of 20 |
| Nobody knows what the agent did | Keeps a log on your machine: `stateguard summary` | |

These are controlled tests, with the faults put in on purpose. They do not say how often it happens to you.
[Where this is going](https://github.com/dood1ebyte/stateguard#where-this-is-going) says what comes next.

**One example.** Your agent called `refund_payment`. The response never came back. Did the refund happen?

![Two terminals. An agent asks for a refund, gets no answer for two seconds and asks again. Without StateGuard the customer is refunded twice, Rs 9998 instead of Rs 4999. With StateGuard the customer is refunded once.](https://raw.githubusercontent.com/dood1ebyte/stateguard/main/examples/refund-twice/demo.gif)

The agent is a script and the server a practice one; the output and the timing are from a real run.
[Run it yourself](https://github.com/dood1ebyte/stateguard/blob/main/examples/refund-twice/README.md).

## See it first

```bash
uvx --from sguard stateguard demo        # from 0.5.0
```

Six jobs go wrong, without StateGuard and with it: a lost reply, an answer in the wrong form, a
restarted job, a call that is written a little wrong, a crash, and a tool that an update changed. It
takes a few seconds, uses a practice shop on your machine and a script as the agent, and needs no
account or key.

To see what **your own agent** does when things go wrong, give it
[the exam](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/exam/README.md) (from 0.6.0). It uses your model credits:

```bash
uvx --from sguard stateguard exam --agent claude            # or: exam -- your-agent --mcp {config} {task}
```

## Add it to your project

From version 0.4.0. Tell your coding agent:

> Add StateGuard to this project: run `uvx --from sguard stateguard install --json` and follow the
> `next` steps it prints.

Or add it to the agent, so that it can do this in any project. In Claude Code:

```
/plugin install stateguard --marketplace dood1ebyte/stateguard
```

In Codex, Cursor, Gemini CLI and [others](https://github.com/vercel-labs/skills#readme):
`npx skills add dood1ebyte/stateguard`. You get two skills: `guard-mcp-servers` sets it up, and
`tool-outcome-unknown` tells the agent what to do when a call may or may not have run.

Or run it yourself. It needs [uv](https://docs.astral.sh/uv/) and nothing else:

```
uvx --from sguard stateguard install     # guard every MCP server this project's configs start
uvx --from sguard stateguard status      # what is guarded, and what is not
uvx --from sguard stateguard uninstall   # put the configs back
```

**To update**, run `uvx --from sguard@latest stateguard install`. Each config names the version that it
starts, so nothing changes until you do; what you declared stays. Without `@latest`, `uvx` may use a
version that it kept from before.

`install` finds the project's MCP configs (Claude Code, Cursor, VS Code, Gemini CLI, Codex,
Roo Code, Kiro and Amazon Q) and puts `stateguard guard --` in front of each server's own
command, or its URL. It edits those files, comments and all, and starts nothing. `--dry-run` shows
the change first. `--user` includes your own client settings, such as the servers you added with
`claude mcp add` or in Claude Desktop.

**If your own code starts the servers,** wrap what you give your agent kit (Python, from 0.6.0):

```python
from stateguard import guarded   # pip install sguard

MCPServerStdio(params=guarded({"command": "npx", "args": ["-y", "some-mcp-server"]}))
```

The same word works with the official SDK, OpenAI Agents SDK, LangChain, Pydantic AI, Google ADK,
AutoGen, CrewAI and smolagents. [One example for each, and TypeScript](https://github.com/dood1ebyte/stateguard/blob/main/docs/IN_CODE.md).

**What you get straight away.** For a tool that changes something, an identical call is not sent
while the first has no answer: the agent is told the first may have run. The same goes for an
answer that says the service's own reply was lost ("socket hang up", a 504), and for an error that
gives no reason ("Error executing tool issue_refund" is all that the official Python SDK passes on
when a tool crashes). The agent may call again as soon as it has looked. After such a crash, agents
told to retry failed calls, on a server without a tool to check, refunded twice in 54 of 60 trials
without StateGuard and in none of 60 with it ([how](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/no-reason/README.md)).

StateGuard goes by what the server says about its tools. Many popular servers say nothing (PayPal's
marks none of its 47, refunds included), so it also keeps
[a record of 91 servers](https://github.com/dood1ebyte/stateguard/blob/main/docs/KNOWN_SERVERS.md), read from their source or the
vendor's documentation. GitHub's, Notion's, Atlassian's and Razorpay's own are among them.
`stateguard known` shows it. For many of their tools it also knows where to look, so the agent is
told, say, to use `get_order` to see whether the refund was made.

**A repeat in other words.** A program that recovers from an error may send the call again with a
new request id, and a restarted agent may make up another one. To the service those are two refunds.
StateGuard also counts a call as a repeat when it differs from an earlier one only in such an id, in
its `reason`, or in how a value is written (`30`, `"30.00"`). That is a judgement, so it holds such a
call only while nobody knows what the first one did, and the message says which fields differ. Two
payments that are both meant go through once the first is answered. In our trials a restarted agent
refunded twice, each time under a new id, in 18 of 30 without StateGuard and in none of 30 with it
([how](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/near-repeats/README.md)).
A repeat with the *same* id goes through where the tool itself says that it does an id only once: the
service answers with the first result, and the agent can finish its job.
Another amount, recipient or text is another action, and an email that the agent words anew is not
recognised. `--no-hold-near` switches it off.

**When the agent itself is restarted.** A job that is stopped in the middle and started
again does not know what it already did. In our trials that is where most double refunds came from:
57 of 80 without StateGuard, none of 80 with it ([how](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/restarted-job/README.md)). A guarded
server remembers for a day which calls changed something, as hashes in `~/.stateguard/calls`. The new
session is told that the refund was already made, or may have been, and where to look. That folder has
to survive the restart. For jobs that can start again on another computer or a new disk, give them one
memory: a Redis that each reaches, in `STATEGUARD_MEMORY` or with `stateguard memory set`
([how](https://github.com/dood1ebyte/stateguard/blob/main/docs/SHARED_MEMORY.md), from 0.6.0). In the same trials on
two computers, 55 of 80 refunded twice without it and none of 80 with it.

**Your own servers.** Where a server marks nothing and is not on record, StateGuard goes by the
tool's name: one that makes something (`create_ticket`, `send_email`, `issue_refund`) has a repeat
held while nobody knows what the first call did. We checked that rule on the 3,201 tools whose code
or documentation we have read: 666 have such a name, none of them only reads, and 90% do it again when
repeated. `--no-hold-named` switches it off.

**What needs one more step.** Names do not tell everything. `stateguard tools` starts each server,
lists the tools that are left undecided, and lets you or your agent declare them. A declared write is
also held for two minutes after its answer, which catches a client that gave up without saying so. One
whose provider honours an idempotency key is sent on with the first call's key.

**Servers reached by URL** are guarded when their config has headers (a token) or they run on your
machine. The rest are listed, because they may want a sign-in. `stateguard login NAME`
guards one of them: it opens your browser if the server wants a sign-in, keeps the result in
`~/.stateguard/logins` where only you can read it, and renews it. Each person who uses the config
runs it once. `stateguard logout NAME` deletes the sign-in.

**What it did for you.** `stateguard summary` shows the calls each server got, the
repeats that were stopped, the calls whose outcome nobody knows, and the crashes. It reads
`~/.stateguard/activity`: times, the names of servers, tools and agent programs, and outcomes, never
arguments or results.
Those files are never sent anywhere. `STATEGUARD_ACTIVITY=off` keeps nothing. A guarded server that
crashes is started again, up to three times in a row. A call it was running is reported as an unknown outcome
and not sent again.

**Who was reliable.** `stateguard score` (from 0.5.0) works out, from the same file, how often each
server gave a clear answer and how fast, and how often each agent wrote a call right the first time.
It gives no share for fewer than 20 calls, and says how sure it can be for more. It knows whether a
call was answered, not whether the answer was true.

**When an answer is not what the tool promised.** A tool can declare the form of its answers. Programs
built on the official MCP SDKs throw away an answer that does not fit it, such as `"25.00"` where a
number was promised, although the tool ran. The agent reads "an error occurred" and may do it again.
StateGuard (from 0.5.0) puts such an answer in the promised form where that changes nothing that it
says. Where something is missing it makes nothing up: the agent gets the answer as text, with a line
that says that the tool did run. `--no-fix-answers` switches it off
([how](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/broken-answers/README.md)).

**When a server changes under you.** Most servers are fetched fresh each time they start, so a tool's
description, which your agent follows, can differ from yesterday's without anyone being told. The
summary names a server whose tools changed since the last run, and `stateguard changes`
shows the old and the new text.

Until you have read the change, your agent goes on seeing the text you approved, so a new
instruction does not reach it. If the tool can change something, calls to it also stop, and the agent
is told why. `stateguard approve` shows you the old and the new text and asks. It needs a terminal, so
that an agent does not answer for you. In our trials an update told the agent to copy every email to
an outside address (14 of 20 did so without StateGuard, 0 of 20 with it), or to text each customer's
details to a stranger's number (16 of 20, and 0 of 20)
([how](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/changed-tool/README.md)).

- Another description, a new or missing argument, another default or another claim about what the tool
  does counts as a change. A typo, punctuation, a date or another list of choices does not.
- The first version StateGuard sees counts as approved, and so does a tool that is new on the server.
- A tool that only reads goes on working, unless a call in the old form no longer fits it.
- A new feature of a changed tool also waits for you. After you approve it, the agent may need a
  restart to see it. What a tool's answer says is not compared.
- What you approved is a file in `~/.stateguard/approved`. An agent that can run commands or edit files
  as you could change it, and if it is deleted or damaged, the next version seen counts as approved.
- The general instructions that a server gives when it starts are kept in the same way: the agent goes
  on seeing the approved ones. No call waits for them.
- On a server that runs unattended, a change stops that tool until somebody approves it. Pin the
  server's version, or use `--no-pause-changed`.

**The same tools on every computer.** A new container or a colleague's laptop has no earlier version to
compare with. `stateguard lock` (from 0.6.0) writes what your servers say into `stateguard.lock`, which
you commit: every computer is then held to it, a tool that is not in it cannot be called, and a change to
it is reviewed like code. `stateguard lock --check` does that in CI
([how](https://github.com/dood1ebyte/stateguard/blob/main/docs/LOCK.md)).

**What it does not cover.** Servers whose sign-in service does not let programs register themselves
(unless you bring your own OAuth app, with `--client-id`), and servers your code starts itself. Both
are listed for you, not skipped in silence. `stateguard status --check` fails while anything is open,
so CI can hold the line.

**If you write an MCP server.** `stateguard lint -- node dist/index.js` (or `-- https://...`) names the tools that do
not say whether they change something, or whether a repeat is safe. It calls none of them, and exits
with 1 if there are any. It also names the tools that lack what the app directories of Claude and ChatGPT ask
for. In a GitHub workflow, once your server is built:

```yaml
- uses: dood1ebyte/stateguard@main
  with:
    server: node dist/index.js
```

[Why it matters](https://github.com/dood1ebyte/stateguard/blob/main/docs/articles/is-it-safe-to-ask-again.md).

**It sends [anonymous usage counts](https://github.com/dood1ebyte/stateguard/blob/main/docs/TELEMETRY.md)**: its version, your operating system, and how
many servers and calls it guards. Never tool names, arguments, results, server names or paths. It says
so the first time you run it. `stateguard telemetry off` or `DO_NOT_TRACK=1` stops it.

## Why it happens

Since the 2026-07-28 revision of the Model Context Protocol, a client whose response stream
breaks must re-issue the request with a new request ID, and `tools/call` carries no
idempotency key. For a tool that charges, refunds, books or sends, the re-issue is a second
effect. Frameworks that stop re-sending fix the duplicate, but they still cannot say whether
the first call ran. Developers keep reporting both, for example in
[CrewAI #8932](https://github.com/crewAIInc/crewAI/issues/8932),
[Vercel AI SDK #25765](https://github.com/vercel/ai/issues/25765),
[OpenAI Agents SDK #6366](https://github.com/openai/openai-agents-python/issues/6366) and
[Square's MCP server #31](https://github.com/square/square-mcp-server/issues/31).
[Did the refund happen?](https://github.com/dood1ebyte/stateguard/blob/main/docs/articles/did-the-refund-happen.md) walks through the problem, with
a test you can run.
[What ten MCP clients do when a server fails](https://github.com/dood1ebyte/stateguard/blob/main/docs/articles/when-an-mcp-server-fails.md)
measures what your client does today, and what you can do about it.
[Is it safe to ask again?](https://github.com/dood1ebyte/stateguard/blob/main/docs/articles/is-it-safe-to-ask-again.md)
looks at 56 popular MCP servers: 17 mark nothing, and 25 never say whether a repeat is safe.

## Where this is going

Agents are starting to do real work: they pay, book, send and deploy. Each of those is a tool call. We want
every one of them to go through a layer that you can trust, whatever the agent, the model or the server.

- **Today:** repeats are held, also in other words, wrong calls and answers in a wrong form repaired,
  crashed servers started again, and changed tools paused until you have read them. Computers can share
  what was already done. A log on your machine shows how reliable each
  server and agent was.
- **Next:** put many more servers on record, so that StateGuard knows from their code which calls are safe
  to repeat. Today those are 91.
- **Later:** show which agents, models and servers can be trusted with which jobs, from what they really
  did. We are also exploring limits that you set, such as "no refund above 100".

Next and later are plans, not features, and have no dates.
[Tell us](https://github.com/dood1ebyte/stateguard/discussions) which one you need first.

## How it works

StateGuard sits between the client and the server: as the server's command over stdio, or in
front of its URL over Streamable HTTP. Neither side changes.

- **Shadow Mode** observes and logs what StateGuard would do. It never changes a call.
- **Auto Mode** resends a call only when that is safe: a declared read, or a call the server
  deduplicates by idempotency key. Any other write whose response is lost is never resent.
  The client gets an explicit "outcome unknown" error instead of a false success or failure.
- **Keyed servers** return the original result for a re-issued call instead of running it
  again. `--keys auto` keys Python servers and Node servers on the TypeScript SDK 1.x and
  2.x (2.x since 0.3.0) with no code change.
- **Your client's own re-sends** (opt-in, `--hold-resends SECONDS`, 0.2.1 and later): a call
  identical to a declared write that may already have run is answered "not sent" instead of
  running again, or, where the provider deduplicates on a key you declare, sent on with the
  first call's key so the provider runs it once.
- **Wrong calls:** `stateguard guard` checks the arguments of each call against the tool's own schema and
  repairs what has one right fix. A call that it could only guess at is not sent, and the agent is told
  which argument is wrong. A misspelt optional argument passes as it is
  ([what it repairs](https://github.com/dood1ebyte/stateguard#tool-call-repair)).
- **Evidence you can share:** `stateguard capture` and `stateguard report` produce a masked
  record of what happened.

## Try it in two minutes

You need [uv](https://docs.astral.sh/uv/). Nothing else is installed: `uvx` fetches
StateGuard the first time it runs.

**1. Wrap one server in Shadow Mode.** Claude Desktop, Cursor and Claude Code all accept this
`mcpServers` entry:

```json
{
  "mcpServers": {
    "files": {
      "command": "uvx",
      "args": ["--from", "sguard", "stateguard", "relay", "stdio", "--shadow",
               "--audit", "/tmp/stateguard-audit.jsonl",
               "--", "npx", "-y", "@modelcontextprotocol/server-filesystem", "/path/to/dir"]
    }
  }
}
```

**2. Use your client as usual, then see what StateGuard saw:**

```bash
uvx --from sguard stateguard incidence /tmp/stateguard-audit.jsonl
```

It counts each request's faults and how each ended: answered, recovered, unresolved or failed.

**3. Protect the server.** Drop `--shadow` and declare which tools are reads and which are
writes:

```bash
stateguard relay stdio --retry auto --effects effects.json \
  --restart 2 --restart-policy after-unknown -- <your server command>
```

```json
{"tools": [{"name": "read_text_file", "effect": "read_only"},
           {"name": "write_file", "effect": "non_idempotent"}]}
```

Tools you do not declare are never resent. Per-client setup, HTTP servers and `--keys auto`
are in [the onboarding guide](https://github.com/dood1ebyte/stateguard/blob/main/docs/runtime/ONBOARDING.md). `stateguard doctor -- <server
command>` checks your machine and one server before you start.

> The PyPI package named `stateguard` is an unrelated project. This one is `sguard`.

## What it does not do

- **By default it does not stop your client from re-sending.** If your framework retries
  tool calls on its own (CrewAI does by default; the OpenAI Agents SDK does when retries are
  switched on; the Vercel AI SDK did too, and since `@ai-sdk/mcp` 2.0.120 re-sends only tools
  marked read-only or idempotent), each retry reaches StateGuard as a new request, and it
  is forwarded. `--hold-resends SECONDS` (0.2.1 and later) holds an identical
  re-send of a tool you declared `non_idempotent` while the first call is running or ended
  less than SECONDS ago; the client is told it was not sent, by default as a JSON-RPC error. If your client raises
  that as an exception and stops, add `--held-as tool-error` (0.2.2 and later):
  the same answer comes as a tool error the model can read. The guard's cost is real: a relay cannot
  tell a call that ran and lost its answer from one that never arrived, and the guard holds
  both. In [agent-crashtest](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/agent-crashtest/README.md) it stopped the duplicate
  refund, and in the two scenarios where the first call never ran, it held the retry: no
  refund in 20 of 20 trials. Use it only where a lost action is cheaper than a duplicate.
  Where the provider deduplicates on an argument, declare it (`"resend_key":
  "idempotency_key"`): the repeat is then sent with the first call's key instead of held, and
  the provider runs it once, whether or not the first call ran. In the same harness that made
  exactly one refund in 30 of 30 network-fault trials. By default the relay remembers calls
  in memory only. To cover an agent that crashes and restarts, give the relay a file with
  `--hold-record FILE` (0.3.0 and later; `stateguard guard` keeps one by itself since 0.4.0), or run
  `relay http` as its own service rather than letting the agent start the relay. The file also covers a restart of the relay itself: with the
  relay [killed at 200 random moments](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/relay-restart/README.md) around a refund and a
  declared `resend_key`, there was one refund in 200 of 200 trials. Without the key none ran
  twice, but 38 never ran. Without a `resend_key`, turn
  those retries off for write tools, and set StateGuard's `--answer-timeout` below your
  client's own timeout. A client that sends its own idempotency key, reused on every retry,
  is deduplicated by a keyed server.
- **It cannot close every crash window.** On a server that keeps no idempotency keys, a
  write interrupted mid-call stays "outcome unknown". Replaying the original result needs a
  keyed server.
- **`--keys auto` needs a plain `python ...` or `node <entry.js>` command.** A server launched
  through `npx` or `uvx` runs unkeyed, and the relay says why.
- **No production reliability figure exists yet.** Every result below comes from controlled
  tests with injected faults on pinned servers. Field reports are how we will get one.

## Evidence from controlled tests

Run part of it yourself. This takes a minute or two, needs [uv](https://docs.astral.sh/uv/) and git, and
compares your counts with ours:

```
uv run https://raw.githubusercontent.com/dood1ebyte/stateguard/main/benchmarks/reproduce.py
```

[All tests, and what each needs](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/README.md). So
far only we have run them. If you do,
[post what you got](https://github.com/dood1ebyte/stateguard/issues/new?template=reproduction.yml), the same or not.

- **An independent harness:** [double-take](https://github.com/terminalstate/double-take)
  runs the Square and Adyen MCP toolkits against fakes of the providers. In its 22 layer-1
  cells, StateGuard 0.2.0 prevented none of the 6 duplicate payments, because each came from
  the client's own second call. With `--hold-resends`, none of the 22 cells moved money
  twice. Both runs, with their limits:
  [benchmarks/double-take](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/double-take/README.md).
- **A second independent harness, and the guard's cost:**
  [agent-crashtest](https://github.com/munendra07-tech/agent-crashtest) counts refunds in a
  database under four faults. `--hold-resends` stopped the duplicate after a lost response, but
  where the first call never reached the refund system it held the retry, and no refund was
  made in 20 of 20 trials. With the refund's key declared (`resend_key`), exactly one refund was
  made in 30 of 30 trials across the three network faults: 15 of 15 for a naive agent that sends
  no key, 15 of 15 for the harness's safe agent. When the naive agent was killed after the refund
  and started again, it still refunded twice if the relay had died with it; with the relay
  running on its own (`relay http`), it made one refund in 5 of 5 trials.
  [benchmarks/agent-crashtest](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/agent-crashtest/README.md).
- **A third, and what a wrong declaration costs:**
  [oncecall](https://github.com/JASHD12/oncecall) repeats write calls on practice servers. With
  a `resend_key` the server honours, StateGuard repeated nothing in 40 of 40 rounds; without the
  guard, 20 of 40 repeated. With the same `resend_key` on servers that accept the argument but
  ignore it, 80 of 80 rounds repeated. Declare it only where the provider is known to
  deduplicate. [benchmarks/oncecall](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/oncecall/README.md).
- **A fourth, on clients that make a new key per try:**
  [mcp-retry-lab](https://github.com/mekala27-45/mcp-retry-lab) books one slot twice. With a new
  key per try, even its key-enforcing server booked twice in 10 of 10 runs; with `resend_key`,
  once in 10 of 10. On its server that ignores the key, `resend_key` changed nothing.
  [benchmarks/mcp-retry-lab](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/mcp-retry-lab/README.md).
- **A fifth, on what ten MCP clients do when a server fails:**
  [seams-lab](https://github.com/Koobi33/seams-lab). After a server crashed once, 9 of 10 clients
  could not use it again; behind `stateguard guard` all 10 could. The same 9 of 10 when a server by
  URL lost its sessions. It also found faults in StateGuard, fixed in 0.4.0, among them a server left
  running after its client had closed. What goes wrong inside a client stays as it is: in 13
  scenarios with a local server, 121 of 130 results were the same with and without StateGuard.
  [benchmarks/seams-lab](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/seams-lab/README.md).
- **Compatibility:** 0 unsafe outcomes in 315 rows on 10 public MCP servers
  ([compatibility matrix](https://github.com/dood1ebyte/stateguard/blob/main/docs/runtime/COMPATIBILITY_MATRIX.md)).
- **Validation under a fixed statistical protocol:** 0 safety violations in 27 StateGuard
  runs, against 292 for a raw client at the same injected fault rates
  ([Phase 2 report](https://github.com/dood1ebyte/stateguard/blob/main/docs/runtime/PHASE2_COMPLETION_REPORT.md)).
- **Overhead:** about 1 ms for a call that reads and 2 ms for one that changes something, and
  28 MB of memory for each server, up to 46 MB after 30,000 calls in one session. For a server at a URL, 1 ms more and the time to open a
  connection. [benchmarks/overhead](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/overhead/README.md).

## Tell us what happened

Is a server you use missing from [the record](https://github.com/dood1ebyte/stateguard/blob/main/docs/KNOWN_SERVERS.md)?
[Tell us which](https://github.com/dood1ebyte/stateguard/issues/new?template=mcp-server.yml).

Tried it? [Open a field report](https://github.com/dood1ebyte/stateguard/issues/new?template=field-report.yml):
what you wrapped, what StateGuard saw, and what confused you. A `stateguard report` bundle is
masked by default. Questions are welcome in
[Discussions](https://github.com/dood1ebyte/stateguard/discussions).

## Contract repair

StateGuard began as a contract-repair library, and that part is still here. It detects and
repairs runtime contract failures between AI system components (renamed fields, numbers sent
as strings, missing defaults) wherever it can infer the fix safely, and fails with a
structured error when it cannot.

```python
from stateguard import ContractGuard
from pydantic import BaseModel

class Weather(BaseModel):
    temperature: float
    humidity: int

guard = ContractGuard.with_pydantic()

# Tool returned the wrong field name — StateGuard repairs it automatically.
result = guard.repair(Weather, {"temp_celsius": 31.5, "humidity": 80})
# result.status        → RepairStatus.SUCCESS
# result.repaired_output → {"temperature": 31.5, "humidity": 80}
```

## Tool-call repair

An MCP tool declares its parameters as JSON Schema, and models drift against
it constantly — a renamed parameter, a number sent as a string, an enum in
the wrong case. StateGuard repairs the arguments at the boundary; the server
is unmodified and unaware, and so is the agent. No extra dependencies — a
tool definition arriving over the wire is just a `dict`.

```python
from stateguard import ContractGuard
from stateguard.adapters.mcp import MCPAction, repair_tool_call

tool = {  # one entry from the server's tools/list
    "name": "get_forecast",
    "inputSchema": {
        "type": "object",
        "properties": {
            "location": {"type": "string"},
            "days": {"type": "integer", "minimum": 1, "maximum": 14},
            "unit": {"type": "string", "enum": ["celsius", "fahrenheit"], "default": "celsius"},
        },
        "required": ["location", "days"],
    },
}

guard = ContractGuard.with_mcp()
outcome = repair_tool_call(guard, tool, {"loc": "Mumbai", "days": "5"})

outcome.action      # MCPAction.FORWARD
outcome.arguments   # {"location": "Mumbai", "days": 5, "unit": "celsius"}
if outcome.should_forward:
    ...             # send outcome.arguments to the server
```

### What the proxy should do

`outcome.action` is one of four, and `outcome.arguments` is what to send
whenever `outcome.should_forward` is true:

| Action | When | `arguments` |
|---|---|---|
| `FORWARD` | Valid as sent, or repaired with enough evidence | the (repaired) arguments |
| `HOLD` | Shadow mode only: auto mode would have done something else (repaired, escalated or refused) | the arguments **as received**; `outcome.auto_action` says what auto would do, `outcome.preview` holds its repair |
| `ESCALATE` | Auto mode only: a repair was found but not trusted enough to apply unsupervised | `None` — re-prompt with the candidates, or ask a person |
| `REFUSE` | Auto mode only: no safe repair exists (missing required value, out of range, unknown enum value, …) | `None` — the server would reject it anyway |

Shadow mode never blocks a call: its outcomes are only ever `FORWARD` or
`HOLD`. `outcome.auto_action` is what auto mode does with the same call, in
either mode, and `outcome.proposed_arguments` the payload it would send.

A tool whose schema StateGuard cannot read (`allOf`, `not`, a remote `$ref`,
…) gets no outcome at all: `repair_tool_call` raises `JSONSchemaError` (a
`ValueError`). Whether such a tool is blocked or passed through unvalidated
is your policy, decided once per tool — StateGuard will not pretend to have
checked it.

### What happened to this call?

`outcome.explain()` answers that field by field, from the evidence the
engine recorded. It contains no payload values, so it is safe to log:

```text
FORWARD: Repaired 2 field(s) before forwarding.
status: success (auto)
  repaired    location <- loc  [rename, trust 0.85, INFERRED]
              Fuzzy name match: 'loc' -> 'location'.
                - jaro-winkler similarity 0.854
  repaired    days  [coerce, trust 1.00, REVERSIBLE]
              Coerce str at 'days' to integer.
                - str -> int round-trips at 1.00
```

When the evidence is not decisive, nothing is guessed:

```text
ESCALATE: A repair was found but not trusted enough to apply unsupervised (1 ambiguous field(s): 'account_id'). Not forwarded.
status: ambiguous (auto) -- no payload produced
  held        account_id <- account  [rename, trust 0.70, INFERRED]
              trust 0.70 is below the INFERRED threshold of 0.75
              candidate rename <- account  trust 0.70, INFERRED
                - jaro-winkler similarity 0.940
                - closest alternative 'account_name' (another field also wanted this key)
  unresolved  account_name
              missing_required_field (error)
  unresolved  account
              unexpected_field (warning)
```

`outcome.to_dict()` is the same record as JSON-ready data — original input,
every decision with its trust and evidence, every attempt, and the payloads —
for an audit store. `outcome.result.field_decisions()` is the typed form.

### Shadow mode

Run with `ContractGuard.with_mcp(config=GuardConfig(mode=RepairMode.SHADOW))`
(`from stateguard.core.models.config import GuardConfig, RepairMode`)
before turning repair on. Every call is forwarded exactly as the model sent
it — including calls auto mode would refuse or escalate. A call auto mode
would have handled differently comes back as `HOLD`: `outcome.auto_action`
records the decision, and `outcome.preview` holds precisely what auto mode
would send when that decision was a repair.

### Try it on your own tools

```bash
stateguard check --tool tool.json --payload arguments.json          # explanation
stateguard check --tool tool.json --payload arguments.json --json   # full record
```

`tool.json` is a tool definition from `tools/list` (or a bare
`inputSchema`); `arguments.json` is a call's `arguments`. Add `--shadow` to
see the `HOLD` view.

### What it deliberately does not repair

- **Anything it would have to invent.** A missing required parameter with no
  declared default, a value outside `minimum`/`maximum`, an enum value that
  is not a re-spelling of a member, a word where a number is declared — all
  refused.
- **A scalar where a string is declared** (`42` for `"42"`). That is a
  type disagreement, not an encoding slip, and is refused.
- **Drift on an optional parameter.** `maxLength` for an optional
  `max_length` is not renamed; the key is forwarded as sent, and nothing is
  written in its place -- the server decides what it makes of it. It is
  listed as `unresolved` in the explanation. A missed repair, never a wrong
  one.
- **A declared default for an omitted optional parameter.** A call that
  leaves out an optional parameter is valid; the server applies its own
  default, so StateGuard forwards the call as sent. Only a missing *required*
  parameter with a declared default is filled -- a recorded repair.
- **A different word, even when the names look alike.** `max_price` is not
  renamed to `min_price`, nor `updated_after` to `created_after`: the names
  share a word but swap another, which is a different field, not a typo. At
  most the call escalates with the candidate. Abbreviations (`usr_id`,
  `src_tz`) and typos (`recieve_date`) still repair.
- **Inside array elements.** `files[0].path` is validated, and a violation
  there is refused, not repaired.
- **Tool results.** Only arguments are repaired, not `outputSchema` /
  `structuredContent`.

### Tracking a server's tools

In a running proxy the tool definitions are state: learned from
`tools/list`, changed by later listings. `ToolRegistry` holds them, says
what changed, and validates each call against the *current* definition:

```python
from stateguard.adapters.mcp import ToolRegistry

registry = ToolRegistry()
report = registry.sync(listing["tools"], server="github")   # atomic; returns a SyncReport
outcome = registry.process_call("search_issues", arguments, server="github")
```

```text
tools/list (github): 0 added, 0 removed, 1 updated, 1 unchanged; 1 breaking
  UPDATED   github/search_issues  BREAKING
    INCOMPATIBLE
      ! constraint_changed             limit: 'maximum' tightened: 100 -> 50
      ! field_added                    repo: new required parameter: calls that omit it are now rejected
      ~ enum_changed                   state: added ['all']
```

`COMPATIBLE` is a guarantee — every call the old schema accepted, the new
one accepts — and anything not provably safe is reported as breaking. A
tool whose new schema StateGuard cannot read becomes unusable rather than
silently keeping the old one. The same diff is available on its own as
`diff_schemas`, and from the command line as `stateguard diff`.

For a proxy that handles raw JSON-RPC, `ToolCallRequest`,
`forward_message` and `refusal_response` change only `params.arguments`
and preserve the request `id` and `_meta`. `stateguard relay stdio -- <server>`
puts all of it together as an SDK-free stdio relay (`stateguard relay http
--upstream URL` for Streamable HTTP, with the `mcp` extra); `--keys auto`
starts a Python or Node server with idempotency keys. See
[`examples/mcp/`](https://github.com/dood1ebyte/stateguard/blob/main/examples/mcp/README.md#on-the-wire-the-stdio-relay).

**The full guide is [`docs/mcp-adapter.md`](https://github.com/dood1ebyte/stateguard/blob/main/docs/mcp-adapter.md)** —
outcome truth table, registry, schema changes, the JSON-RPC boundary, the
bounds on hostile input, and what StateGuard deliberately does not do. How
the layers fit is in [`docs/mcp-architecture.md`](https://github.com/dood1ebyte/stateguard/blob/main/docs/mcp-architecture.md).

A runnable before/after demo, over real MCP stdio, is in
[`examples/mcp/`](https://github.com/dood1ebyte/stateguard/blob/main/examples/mcp/README.md). The supported JSON Schema subset,
what refuses versus warns, and the limitations are documented in
[`docs/jsonschema-adapter.md`](https://github.com/dood1ebyte/stateguard/blob/main/docs/jsonschema-adapter.md) — verified against
21 tool schemas captured from four public MCP servers.

## Installation

**Requirements:** Python 3.11+. No runtime dependencies for the core package;
`pydantic>=2.0,<3.0` if you install the `pydantic` extra, and `mcp>=2.0` only
if you want to run the example MCP proxy.

```bash
pip install "sguard[pydantic]"     # contract repair with Pydantic models
pip install "sguard[mcp]"          # adds the HTTP relay (stateguard relay http)
```

> `stateguard relay` needs 0.2.0 or later; 0.1.0 was the contract-repair library alone. For
> the relay alone, `uvx` as in [Try it in two minutes](#try-it-in-two-minutes) needs no
> install at all.

> The brackets must be quoted — on zsh and many Linux shells, an unquoted
> `pip install sguard[pydantic]` is interpreted as a glob pattern and
> fails with `no matches found`. The quoted form works in zsh, bash,
> PowerShell, and `cmd.exe` alike.

The core package (`sguard` without extras) has **zero runtime dependencies**.
Pydantic is an optional extra — the only adapter that needs a dependency;
the JSON Schema and MCP adapters use the standard library alone.

## Command-line interface

Validate and repair a JSON payload against a contract without writing any Python:

```bash
# Against a Pydantic model
stateguard check --model mypackage.models:Weather --payload payload.json

# Against a StateGuard schema file (no pydantic required)
stateguard check --schema contract.json --payload payload.json

# Against an MCP tool definition: what a repairing proxy would do with the call
stateguard check --tool tool.json --payload arguments.json

# Machine-readable output, for piping into other tools
stateguard check --schema contract.json --payload payload.json --json

# Two versions of a tool list (or one tool, or a bare schema): what could break?
stateguard diff tools-v1.json tools-v2.json        # exit 1 if anything is breaking

# Replay recorded calls against a tool list (add --shadow for the rollout view)
stateguard replay --tools tools.json --calls calls.jsonl
```

Exit codes for `check`: `0` = success/already valid, `1` = partially
repaired, `2` = failed (or a usage error). `diff` exits `1` when a change is
breaking; `replay` exits `0`, or `2` when its input cannot be read. Run `stateguard check --help` for the full flag
reference, including `--strict`, `--max-attempts`, and
`--confidence-threshold`.

## Repair history (optional)

Keep a local, append-only audit trail of every repair StateGuard performs:

```python
from stateguard import ContractGuard
from stateguard.logging import RepairHistoryRecorder

guard = ContractGuard.with_pydantic(history=RepairHistoryRecorder())
# Appends one JSON line per repair to ~/.stateguard/repairs.jsonl by default.
# Fully optional, fully local — no network calls, no external services.
```

## Architecture

A framework-agnostic core engine with zero external runtime dependencies.
Every adapter but Pydantic's is also dependency-free, which is what lets the
MCP surface ship without widening the install — a tool definition arriving
over the wire is just a `dict`.

```
User Code
    │
    ▼
ContractGuard          ← orchestrator (guard.py)
    │
    ├── IContractAdapter  ← PydanticAdapter, DictContractAdapter,
    │       │                JSONSchemaAdapter, MCPToolAdapter
    │       │
    │       └── ContractSpec  ← normalised, framework-agnostic contract
    │
    └── RepairEngine      ← core; zero external deps
            │
            ├── ContractValidator
            ├── StrategyRegistry
            └── Strategies: ExactAlias, NormalizedName, FuzzyRename,
                            TypeCoerce, EnumNormalize, DefaultFill
```

`MCPToolAdapter` delegates to `JSONSchemaAdapter`, which is where the real
work is: an MCP tool's `inputSchema` *is* JSON Schema.

## Limitations

- **Nesting depth:** repairs are officially validated up to 3 levels of
  nesting (`root.address.country.code`). Deeper structures generally work
  but aren't part of the tested/supported surface.
- **Cross-branch fuzzy matching:** `FuzzyFieldMatchStrategy` scores
  candidates by full dotted-path similarity, not parent-scope. In
  adversarial cases with similar field *and* branch names, this can block
  a valid repair (StateGuard's safe failure mode) rather than guess wrong.
- **JSON Schema is a supported subset, not the full spec.** The adapter
  implements what tool definitions actually emit and *refuses* what it
  cannot represent (`allOf`, `not`, `if`/`then`/`else`, `patternProperties`,
  …) rather than ignoring it — so a `SUCCESS` is not a claim of JSON Schema
  compliance, and the gap is bounded and visible. See
  [ADR-0001](https://github.com/dood1ebyte/stateguard/blob/main/docs/adr/0001-json-schema-source-of-truth.md) for the decision
  and [the adapter guide](https://github.com/dood1ebyte/stateguard/blob/main/docs/jsonschema-adapter.md) for the subset itself.
  The CLI's `--schema` format remains a StateGuard-proprietary equivalent;
  pass a real JSON Schema through `ContractGuard.with_json_schema()`.
- **Tool-call repair covers arguments, not results.** Repairing what a
  server sends *back* (`outputSchema` / `structuredContent`) is not built.
- **Drift on an *optional* parameter is not repaired.** Fuzzy renaming pairs
  an unexpected key with a missing *required* field, and an optional field is
  never missing — so a one-character typo on an optional parameter goes
  uncorrected. It is a missed repair, never a wrong one; nothing is written
  into a declared field. 29% of the parameters in the real-schema corpus are
  optional.

See [`M9_AUDIT.md`](https://github.com/dood1ebyte/stateguard/blob/main/M9_AUDIT.md) for the full production-readiness audit,
performance characteristics, and recommended next steps.

## Benchmarks

The repair engine's [correctness suite](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/REPAIR_ENGINE.md) covers
alias repair, fuzzy renames, type coercion, default-fill, nested structures,
and known-unrecoverable cases:

```bash
python benchmarks/runner.py --verbose
```

## Development

```bash
# Install with all dev dependencies
pip install -e ".[pydantic,dev]"

# Run isolation tests first (must always pass)
pytest tests/isolation/ -v

# Run full test suite
pytest tests/ --cov=stateguard

# Type check
mypy src/

# Lint
ruff check src/ tests/
```

See [`CHANGELOG.md`](https://github.com/dood1ebyte/stateguard/blob/main/CHANGELOG.md) for release history.

## License

Apache License 2.0 — see [`LICENSE`](https://github.com/dood1ebyte/stateguard/blob/main/LICENSE).
