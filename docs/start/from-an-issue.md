# You saw a tool call run twice

You probably arrived from a GitHub issue where an MCP tool call was sent again after a
timeout, a 5xx or a dropped connection, and the tool ran twice. Or the agent was told the
call failed when it had run.

## What is going on

- The client sent `tools/call`. The server ran the tool. The answer never arrived.
- From the client's side, "the call failed" and "the call ran and the answer was lost" look
  the same.
- Since the 2026-07-28 MCP revision, a client whose response stream breaks must re-issue the
  request with a new request ID. `tools/call` has no idempotency key, so the server cannot
  recognise the re-issue as a duplicate.

## What you can do today, with or without StateGuard

1. **Never re-send a write after the request may have reached the server.** Re-send only
   reads (`readOnlyHint`) and tools that are truly idempotent (`idempotentHint`), or calls
   that provably never left the client.
2. **Tell the model the truth.** After a lost answer to a write, the result is "the outcome
   is unknown; check before trying again", not "failed".
3. **Give the server a way to answer.** A key per logical operation, kept with the result,
   lets the server return the first result instead of running the tool again.

## What StateGuard adds

StateGuard does those three things without changing your client or your server. It
re-sends only declared reads and keyed calls, answers "outcome unknown" for any other lost
write, and keys Python and Node (TypeScript SDK 1.x and 2.x) servers with `--keys auto`.

One limit matters here: StateGuard cannot tell your framework's own retry from a new call.
If the duplicate in your issue came from the framework re-sending (CrewAI's MCP retries,
`maxRetries` in the Vercel AI SDK before `@ai-sdk/mcp` 2.0.120, `max_retry_attempts` in the OpenAI Agents SDK), switch
that off for write tools as well. StateGuard then turns the lost answer into an explicit
"outcome unknown".

Start in Shadow Mode, which changes nothing and logs what it would have done:
[the two-minute quick start](../../README.md#try-it-in-two-minutes).

## Tell us how it went

[Open a field report](https://github.com/dood1ebyte/stateguard/issues/new?template=field-report.yml).
If StateGuard did not fit your case, that report is just as useful.
