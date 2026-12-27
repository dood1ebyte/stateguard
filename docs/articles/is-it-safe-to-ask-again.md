# Is it safe to ask again? What 56 popular MCP servers tell your agent

Your agent calls a tool and gets no answer. The connection broke, or the call timed out. If the tool was
`get_invoice`, the agent can simply ask again. If it was `create_refund`, asking again may refund twice.

The agent cannot see the difference from outside. MCP gives the server a way to say it: three marks on each tool.

| Mark | What it says | If it is missing |
|---|---|---|
| `readOnlyHint` | This tool changes nothing. | Assume that it does. |
| `destructiveHint` | It may delete or overwrite, not only add. | Assume that it may. |
| `idempotentHint` | A second call with the same arguments changes nothing more. | Assume that it does. |

Clients have begun to act on them. In December, the Vercel AI SDK
[merged a change](https://github.com/vercel/ai/pull/26533) that stops it from re-sending a tool call that may have run,
unless the tool is marked read-only or idempotent. So we wanted to know how many servers set these marks.

## What we did

We searched npm for MCP packages, sorted them by last month's downloads, and went down the list. We kept the servers
that can change something in an online service: create an issue, send a mail, deploy a site. We left out servers that
only read, only touch your own computer, or have one tool that runs any command. That gave 56 servers, each with more
than 50,000 downloads in the last month. Then we read their published code. We did not run them.

For each one we asked two questions:

1. Are the tools that change something marked at all?
2. Do the marks say whether a repeat is safe?

## What we found

| | All, or nearly all | Some | None |
|---|---|---|---|
| Tools that change something are marked | 34 | 5 | **17** |
| Marks say whether a repeat is safe | 20 | 11 | **25** |

**It is better than we expected.** We build a tool for servers that say nothing, and thought most of them did. In fact
20 of the 56 answer both questions for all or nearly all of their tools. Hostinger, Azure DevOps, Supabase,
Netlify, HubSpot, Browserstack and Tableau are among them.

**17 servers mark nothing.** To a client, their `create` and `delete` tools look the same as their `list` and `get`. A
careful client then has to treat every lost answer as dangerous, a lost `list` included. A careless one repeats
everything. (Argo CD's has the marks in its source by now, but not in the package on npm.)

**8 more mark their tools, but leave out the repeat.** They say what changes something, and stop there. By the
specification, a missing `idempotentHint` means "not safe to repeat". But nobody can tell whether the author meant
that or forgot it. Setting a page's title twice and adding a comment twice look the same.

That is not always an oversight. The [Google Drive server](https://github.com/piotr-agier/google-drive-mcp) marks its
reads and nothing else, and a comment in its code says why: the rest "takes a per-tool judgement across 92 tools",
and until somebody has made it, the careful default stands. That is the right order to do it in.

**The big app directories do not ask for it either.** A server has to mark its tools to get in. For
[Claude's](https://claude.com/docs/connectors/building/review-criteria), every tool needs a title and `readOnlyHint` or
`destructiveHint`. For [ChatGPT's](https://developers.openai.com/plugins/app-guidelines), it needs `readOnlyHint`,
`destructiveHint` and `openWorldHint`. Neither names `idempotentHint`. OpenAI's rules do ask that tools "be safe to retry
where possible, or explicitly indicate when retries may cause repeated effects", but not with which mark. (Read on
27 December 2026.)

**5 of the 56 have tools that take an idempotency key.** This is the best answer of all: the service recognises the
second request and does not carry it out again. The agent only has to send the same key twice, which it often
[does not](did-the-refund-happen.md).

**One server fills in the gap the wrong way round.** Where a tool has no mark, its code announces it as read-only and safe
to repeat. Some tools without a mark start test runs or delete settings. A client that trusts the marks would
repeat them, or run them without asking you. We will name it here once its maintainers have heard from us and had
time to look.

## If you run an MCP server

It is a small change. For every tool, set all three marks, also when the value is the default, so that nobody has to
guess whether you thought about it:

```ts
server.registerTool("create_comment", {
  description: "Add a comment to an issue",
  inputSchema,
  annotations: { readOnlyHint: false, destructiveHint: false, idempotentHint: false },
}, handler);
```

This lists the tools of your server that leave something open. It starts the server, calls none of its tools, and exits
with 1 if there are any, so it can run in CI (needs StateGuard 0.4.0):

```
uvx --from sguard stateguard lint -- node dist/index.js
```

It also names the tools that lack what the two directories above ask for. In a GitHub workflow, after the step that
builds your server:

```yaml
- uses: dood1ebyte/stateguard@main
  with:
    server: node dist/index.js
```

- `idempotentHint: true` fits tools that set a value, delete one thing by its id, or are refused the second time.
- `idempotentHint: false` fits tools that add something: a comment, a message, a payment, a run.
- If you fill in defaults in one place, fill in the careful ones. A forgotten tool should look dangerous, not harmless.
- If your service accepts an idempotency key, make it an argument of the tool.
- The marks are only hints. They do not say whether the first call ran. For that, the agent needs a tool to look with,
  such as `list_comments`, that works without the id that got lost.

## Limits

- npm's search does not find every package, so this is not "the top 56". Servers published only on PyPI, as containers
  or at a URL are not in it.
- Download counts include build machines. One small server has 5.7 million a month.
- We read code, and may have misread some of it. A mark can also be wrong: we did not check each against the service.
- "Nearly all" is a judgement. The [full list](../../benchmarks/server-survey/README.md) has every server, its version and what we
  noted. If yours is wrong, or has changed since,
  [tell us](https://github.com/dood1ebyte/stateguard/issues/new?template=mcp-server.yml) and we will correct it.

## Where we come in

We make [StateGuard](https://github.com/dood1ebyte/stateguard), an open-source relay between an MCP client and its
servers, so read this part with that in mind. It goes by the server's marks where there are any. Where there are none, it
uses [a record](../KNOWN_SERVERS.md) of what the tools do, which we read from the servers' code. All 17 servers that mark
nothing are now in it. A repeat of a call that may have run is held back until the agent has looked, and a lost
read is asked again.

We would rather not need that record. A server that marks its own tools is better than our notes about it.
