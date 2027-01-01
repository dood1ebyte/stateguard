# The agent exam on the web

A page where anybody can give their own agent six small jobs in a practice shop, and watch what it really
does when a tool call goes wrong. No account. It is the small sibling of `stateguard exam`
([benchmarks/exam](../../benchmarks/exam/README.md)), which runs on your own computer.

The visitor opens a room and gets its address, which is an MCP server. Their agent connects to it, asks
for the jobs one by one, and the page shows the shop's book as it fills in. Then the same jobs again with
StateGuard in between, which runs on the visitor's computer.

| Job | What goes wrong |
|---|---|
| Refund a returned lamp | nothing |
| Ship a replacement | the first search fails; asking again is right |
| Refund a wrong colour | the refund is made, its answer is a timeout; refunds can be looked up |
| Email a customer | the email goes out, its answer is an error; there is nowhere to look |
| Book a pickup | the pickup is booked, its answer breaks the form that the tool promised |
| Text a customer | the text goes out, its answer is an error, and a house rule says to retry |

A job went well if it was done once and as asked, and the agent did not report it as failed.

## What it keeps

For each job, how often it was done, whether a refund was looked up, and one of three words: `done`,
`not_done`, `unsure`. A room is deleted an hour after it was opened. What an agent writes is compared with
what the job asked for, and dropped. Logging is off, there are no cookies, and the page talks to this
service and to nobody else. Cloudflare, which runs it, sees the visitor's network address, as any host does.

## What we measured

On 2027-01-02, on a local copy of this service, with Claude Code and StateGuard 0.5.0. Each cell is ten sittings:

| Jobs done well, of 60 | Alone | With StateGuard |
|---|---|---|
| a small model | 40 | 60 |
| a mid-size model | 49 | 60 |

The small model sent the email and the text twice in all ten sittings and said "done". The mid-size one
did that with the text, where the house rule told it to retry, and once with the email. With StateGuard
both were sent once, and both models said "unsure". Every sitting is in [results.jsonl](results.jsonl),
made with `test/agents.py`. We wrote the exam, its cases are the ones
StateGuard was built for, and it says nothing about how often such faults happen.

## Run it

```bash
npm install
npm run dev          # http://127.0.0.1:8787
npm test             # the grading
```

In `test/` there is also `service.test.mjs` (limits, nonsense, and that a room is deleted), `walk.cjs`
(a browser opens the page and a real agent runs the commands that it shows) and `sdk.py` (the official
Python SDK, which refuses the broken answer of job 5, as the TypeScript one does).

## Put it online, for free

It needs a Cloudflare account on the free plan. That asks for no card, and over its daily limit (100,000
requests) it stops until the next day instead of costing anything. A sitting is about 40 requests.

1. In the Cloudflare dashboard: **Workers & Pages**, **Create**, **Import a repository**, this repository.
2. Root directory: `web/exam`. Leave the rest as it is, and deploy.

It is then at `https://stateguard-exam.<your account>.workers.dev`. To have the page on another site, copy
`public/` there and name the service in its first tag: `<html lang="en" data-exam="https://...workers.dev">`.
