# Ten MCP clients with and without StateGuard, in seams-lab

Run on 2026-12-27. [seams-lab](https://github.com/Koobi33/seams-lab) (commit `b15074f`, MIT, by Koobi33) is a
fault-injection harness for MCP clients: servers that crash, restart, hang, close half a connection or ask for a
wait, and a record of what each client does. By its own count it has led to 31 issues and 18 pull requests in 23
projects, the Vercel AI SDK among them. It was not written with StateGuard in mind, and we did not write any of its
scenarios.

We ran it twice: each client straight against the harness's servers, and the same with `stateguard guard --` in
front of the server's command or URL. No client was changed or configured.

## Result

Ten clients: the official TypeScript SDK, Vercel AI SDK, LangChain.js, Mastra, OpenAI Agents (JavaScript and
Python), mcp-use, Genkit, Cline SDK and Pydantic AI.

| What goes wrong | Without StateGuard | With it |
|---|---|---|
| The server's process crashed during a call. Do later calls work? | **1 of 10** clients; in the other 9 the server's tools stay dead | **10 of 10** |
| A server by URL was restarted and lost its sessions. Do later calls work? | **1 of 10** | **10 of 10** |
| The server closed its output but keeps running. Does the call end? | **2 of 10**; 8 were still waiting when the harness gave up after 15 s | **10 of 10**, in 1 to 6 ms, as "outcome unknown" where the client passes the error on |
| The stream with the answer broke off before the answer (URL). Does the answer still arrive? | **8 of 10**; one fails, one hangs | **10 of 10** |
| The client is done. Is the server told that the session is over (URL)? | **5 of 10** | **10 of 10** |
| A server that ignores both the end of its input and SIGTERM. Is it gone after the client closed? | **9 of 10** | **10 of 10** |
| The token was revoked (HTTP 401 or 403). Does the error say so? | **1 of 10** names the status; 6 pass on the server's own words, 3 say nothing about it | **8 of 10**; the two OpenAI Agents SDKs replace every error with their own text |

Mastra is the client that recovers from both kinds of restart by itself.

"Outcome unknown" is the point of the third row, and of the first: the call may have run. A client that only hears
"Connection closed" cannot tell that from a call that never left.

**What did not change.** Thirteen scenarios with a server started by a command ran on all ten clients: errors,
cancelling, a crash, a restart, parallel calls, structured results, questions to the user, unknown fields, several
pages of tools, a 40 MB answer, a hung tool, a slow one with progress, and the July 2026 way of asking for input.
Of the 130 results, 9 changed: the recoveries in the first row. The other 121 are the same with and without
StateGuard. On the official SDK we ran all 48 scenarios of this kind, and 45 are the same. The other three are the
crash and the closed output from the table, and the protocol version test, where the same versions work and one more
request, the end of the session, is seen.

So it does not fix what goes wrong inside the client. If a client cannot take a 40 MB answer, or stops waiting for a
slow tool, or does not tell the server that a call was cancelled, that is still so.

## What it found in StateGuard

The first run was worse than this table. All of it is fixed in 0.4.0; the table is from the run after the fixes.

- **A server that ignores the end of its input was left running for good.** Clients end such a server with SIGTERM
  and then SIGKILL. With the relay in between, both ended only the relay. 0.3.0 does this too.
- **`stateguard guard` did not start a server again that crashed during a call**, only one that crashed between
  calls. The official SDK, the one client we had run by then, stayed dead with StateGuard too.
- When we changed that, our own tests showed that a repeated refund could slip through in the moment in which the
  new server had not listed its tools yet. A repeat now waits for the list.
- Servers by URL: the wait that a server asks for before a reconnect was ignored; the session was not ended when the
  client ended StateGuard with a signal; and a `ping` from the server went unanswered with Cline, whose stdio client
  does not answer one.

## How it was run

- StateGuard: this repository at the commit that added this page, Python 3.13, `stateguard guard` with its default
  settings, usage counts off. Node 22.23.5, Linux.
- Clients: MCP TypeScript SDK 2.4.0, AI SDK MCP client 2.0.110, LangChain MCP adapters 2.0.3, Mastra MCP 2.12.0,
  OpenAI Agents 0.23.1 (JavaScript) and 0.30.0 (Python), mcp-use 2.5.0 (TypeScript), Genkit MCP 1.44.0, Cline core
  0.2.2, Pydantic AI 2.84.0.
- [`harness.patch`](harness.patch) is our one change to the harness: with `SEAMS_PREFIX` set, it puts that command in
  front of the server a scenario starts, or bridges to its URL. Without it the harness is as published.
- The harness's servers are its own test servers. No model and no real service is involved.
- [`results.jsonl`](results.jsonl): one line per client, scenario and arm, with the harness's own words for the
  outcome.

```
git clone https://github.com/Koobi33/seams-lab && cd seams-lab && git checkout b15074f
git apply harness.patch && npm ci
export SEAMS_PREFIX='["stateguard", "guard", "--"]'      # leave it out for the other arm
node_modules/.bin/tsx bin/seams-lab.ts matrix --clients mcp-sdk --scenarios restart,session,stdiotransport
```

## Limits

- Each cell ran once per arm. The outcomes are deterministic by design, but the times are single measurements on a
  machine that ran several clients at once.
- With a server by URL, the client reaches StateGuard over stdio. A client's own mistakes with HTTP disappear with
  that, and its mistakes with stdio appear.
- "Works again after a crash" means the harness's own server, which keeps nothing in memory between calls. A server
  that does starts empty, as it would after any restart.
- StateGuard gives a server that ignores SIGTERM 0.7 or 1.5 seconds before it kills it. Most clients give it two.
- The harness has drivers for 32 clients. We ran ten: eight that install from npm, and two Python SDKs. Not run:
  Goose, Gemini CLI, Claude Agent SDK, LiteLLM, the Go and Rust SDKs and sixteen Python frameworks.
