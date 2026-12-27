# What ten MCP clients do when a server fails

An agent calls a tool that refunds a customer. Halfway through, the MCP server crashes. What does the agent hear?

We tried it with ten MCP clients. Six say "Connection closed". One names the exit code. Two say "An error occurred
while running the tool." One, Mastra, says this:

> The tool may have run on the server, so it was not called again.

That is the sentence the agent needs. The refund may have gone out. An agent that hears only "error" has every reason
to try again.

This is a report on that and six other failures: what each client does by default, and what you can do about it.

## How we tested

[seams-lab](https://github.com/Koobi33/seams-lab) is an open-source fault-injection harness for MCP clients by
Koobi33. It starts small servers that crash, hang, restart or close half a connection, and records what the client
does. We did not write any of its scenarios.

We ran it on 27 December 2026 with ten clients: the official TypeScript SDK, Vercel AI SDK, LangChain.js, Mastra,
OpenAI Agents for JavaScript and for Python, mcp-use, Genkit, Cline SDK and Pydantic AI. Every client had its default
settings. No model was involved, so this is about the plumbing and not about how clever the agent is.

## What happens by default

| What goes wrong | What the ten clients do |
|---|---|
| The server crashes during a call | All ten notice within a second. **One** says that the call may have run |
| The next call after that crash | **Nine** fail every later call we made. One starts the server again |
| A server by URL restarts and forgets its sessions | **Nine** fail every later call we made. One opens a new session |
| A tool takes 70 seconds | **Seven** give up after 60 seconds, one after 5. Two wait for the answer |
| A tool never answers | Eight give up, after 60 or 5 seconds. **Two** were still waiting after 75 |
| The server closes its output but keeps running | **Eight** were still waiting after 15 seconds. Two notice at once |
| You cancel a call | Seven tell the server, and the tool stops. With **three**, it runs to the end |

None of this makes a client bad. Several of these are open issues with a fix waiting, many of them reported by the
harness's author, and versions move fast. But if you build on one of these clients today, this is what you get.

## Two things to take from it

**A timeout is not a failure.** Eight of ten clients stop waiting for a tool at some point, and what they pass on is
that the request timed out, or just that an error occurred. The tool may have done its work by then. If it sends money
or email, "timed out" means "nobody knows", and the safe next step is to look, not to repeat.

**A crash lasts longer than the crash.** One restart of a server, for a deployment say, and in nine of ten clients its
tools keep failing, although the server is fine again. The agent does not see "the server was restarted". It sees a
tool that no longer works.

## What you can do

1. **Say "unknown" when it is unknown.** Where you turn a tool error into text for the model, treat "Connection
   closed" and "Request timed out" on a tool that changes something as their own case: *this may have happened; check
   before you repeat it.*
2. **Give the agent a way to look.** Next to `create_refund`, it needs something like `list_refunds` that works
   without the id that got lost.
3. **Give write tools a key.** If the tool takes a request id and the server refuses a second call with the same id, a
   repeat is harmless. This is the best fix there is, and it is on the server's side.
4. **Set the timeout yourself.** Look up your client's default. In the Python OpenAI Agents SDK it is 5 seconds, less
   than many real tools need. The Vercel AI SDK and Pydantic AI were still waiting for a hung tool when we stopped at 75.
5. **Build a new client after "Not connected" or "Session not found".** Most clients will not do it for you.
6. **Break your server in the middle of a call, once, before production does.** seams-lab shows how your client
   takes it (Node.js 22 or newer):

   ```
   git clone https://github.com/Koobi33/seams-lab && cd seams-lab && npm install
   npm run seams-lab -- run --client ai-sdk --scenario restart
   ```

## Where we come in

We make [StateGuard](https://github.com/dood1ebyte/stateguard), an open-source relay that sits between any MCP client
and its servers, so read this part with that in mind. We ran the same scenarios with version 0.4.0 in front of each
server:

- After a crash, and after a lost session, later calls work again in all ten clients.
- A server that closes its output is noticed in all ten, within 6 milliseconds.
- In eight of ten, the error now says that the outcome is unknown and that the call may have run. The two OpenAI
  Agents SDKs replace every error with their own sentence, so there it does not get through.

And what it does not change: a client that gives up after 60 seconds still does, one that waits forever still waits,
and one that does not tell the server about a cancelled call still doesn't. Those have to be fixed in the client.

The first run did not flatter us either. The harness found that StateGuard itself left a stubborn server running
after the client had closed, and that it did not start a server again that had crashed during a call. Both are fixed.

The [full record](https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/seams-lab/README.md) has the versions,
all 408 results, the exact commands and the limits: each case ran once per client, and we ran ten of the 32 clients
the harness knows.

If one of these has happened to you, we would like to hear about it:
[tell us what happened](https://github.com/dood1ebyte/stateguard/issues/new?template=field-report.yml).
