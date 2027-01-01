# One memory for several computers

From 0.6.0. StateGuard remembers for a day which calls changed something, so that a job that is
stopped and started again does not pay, book or send twice. It remembers them on the computer it runs
on. If your jobs can start again somewhere else, in a new container, on another worker or on a
colleague's laptop, give those computers one memory.

What they share is a [Redis](https://redis.io) (5 or later, or Valkey) that each of them reaches. Any
will do: one you already have, or `docker run -p 6379:6379 redis`. StateGuard speaks to it directly and
needs no extra package.

## Set it

**Containers, queues and CI:** set a variable where the agent runs, from your secrets.

```
STATEGUARD_MEMORY=rediss://user:password@redis.example.com:6379
```

Many MCP clients hand a server only a few variables. If yours does, pass it on in the server's `env`. In
Claude Code's `.mcp.json` that is `"env": {"STATEGUARD_MEMORY": "${STATEGUARD_MEMORY}"}`, so that the
address itself is not in the file. [`guarded()`](IN_CODE.md) passes it on by itself.

**Your own computer:** run this once, and restart the MCP client.

```
uvx --from sguard stateguard memory set
```

It asks for the address, checks it and keeps it in `~/.stateguard/memory`, readable for you alone.
`stateguard memory forget` removes it.

`stateguard guard`, which `stateguard install` puts in front of your servers, then uses it. With
`stateguard relay`, add `--hold-record shared`.

## Check it

```
$ stateguard memory
The shared memory works: the Redis at redis.example.com:6379.
  npx @paypal/mcp
     started on worker-7 just now
     started on worker-3 2 hours ago
```

Run a job on both computers, then look. Both have to be listed under the same server. A server is the
same if its command is, apart from versions and from the folders that things are in: `npx
@paypal/mcp@1.2.0` and `npx @paypal/mcp`, `/home/me/shop.py` and `/app/shop.py`. If a server is listed
twice, its command differs in something else.

**Different work in one Redis.** Add `?project=NAME` to the address. Projects do not see each other's
calls. Use it for test and production, and for customers whose accounts have nothing to do with each
other. In the same project, the same refund from two computers is the same refund.

## What happens

- **A job starts again on another computer.** When the agent sends the same refund, it is told that the
  refund was already made, or may have been, and where to look. Once it has looked, it can go on.
- **Two computers send the same call at the same moment.** One is sent, the other is held.
- **The Redis cannot be reached at the start.** The server does not start, and says why, after five
  seconds of trying: whoever set a shared memory relies on it. `STATEGUARD_MEMORY=off` starts without.
- **The Redis goes away while a job runs.** The job goes on with what this computer remembers, and
  `hold_record_failed` is in the audit log (`--audit FILE`). When it is back, what ended in between is
  written.

Before a call that changes something there are up to five round trips to the Redis, and two after it. With
one on the same machine that took 0.3 and 0.1 ms, and with one that is 20 ms away 105 and 42 ms. Reads
do not wait for it. Put it near the agents.

## What is stored

The name of the tool, hashes of the arguments, the number the client gave the request, the state
(running, answered, unknown) and the time. For a tool that takes an idempotency key, also that key, so that
a repeat can send the same one. For `stateguard memory`, the server's short name and the computers' names.
Never arguments or answers. Every key begins with `stateguard:1:` and deletes itself after a day.

A hash of a short, guessable argument can be guessed. Give the Redis a password, use `rediss://` outside
your own network, and treat its content as internal.

## Limits

- Redis can forget: when it restarts without persistence, when it is full and set to evict keys
  (`noeviction` is the safe setting), or when it fails over to a copy that is behind.
- A computer that cannot reach the Redis for three seconds while its call runs looks to the others like
  one that was killed: they may send the call again once their agent has looked.
- Approvals of changed tools and the activity log stay on each computer.
- Redis Cluster is not supported. A managed Redis with one endpoint is.

[How we tested it](../benchmarks/restarted-job/README.md): jobs killed in the middle of a refund and
started again on another computer.
