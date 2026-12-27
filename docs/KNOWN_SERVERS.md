# The servers StateGuard already knows

An agent that got no answer from a tool has to know one thing before it tries again: did the tool
change something? MCP servers can say so (`readOnlyHint` and the other annotations). Many popular
ones do not. PayPal's has 47 tools, `create_refund` among them, and marks none.

StateGuard keeps a record of those servers: 33 servers and 1045 tools so far, together about
10 million downloads a month. A server run through
`stateguard guard` is looked up in it by its package name, so nobody has to declare anything.

```
stateguard known              # every server on record
stateguard known paypal       # each of its tools
```

## What it does with it

| On record as | What StateGuard does |
|---|---|
| **write**: a repeat does it again | While the first call has no answer, an identical one is not sent. The agent is told that the first may have run. |
| **write with a key**: the provider deduplicates on an argument | The repeat is sent with the first call's key, so the provider answers with the first result, or does it now if it never ran. Only if the running server's tool has that argument. |
| **repeatable**: a repeat changes nothing more, or is refused | Nothing. A repeat goes through. |
| **read** | A call that got no answer is asked again. |
| not on record | Nothing, unless the server marks the tool or you declare it. |

What you declare (`--writes`, `--reads`, `--write-key`) wins over everything. What the server says
about its own tools wins over the record, except where it is known to be wrong: Notion's server
marks its two searches as destructive.

## The record

Downloads are per month, December 2026.

| Server | Downloads | Writes | Repeatable | Reads | Keys | |
|---|---|---|---|---|---|---|
| `@notionhq/notion-mcp-server` | 1.8M | - | - | 2 | - | Marks every tool that is not a GET as destructive, its searches included. |
| `@modelcontextprotocol/server-gitlab` | 1.6M | 4 | 3 | 2 | - | Marks none of its tools. GitLab refuses a second branch, project or open merge request of the same name or source. |
| `mcp-atlassian` | 1.5M | 12 | 2 | - | - | Marks its reads, and marks its create tools only as not destructive, which says nothing about a repeat. |
| `@zereight/mcp-gitlab` | 815K | 78 | 66 | 145 | - | Marks its reads and its deletions, not the tools that create something. |
| `@modelcontextprotocol/server-slack` | 794K | 2 | 1 | 5 | - | Marks none of its tools. |
| `@launchdarkly/mcp-server` | 666K | 9 | 6 | 15 | - | Marks none of its tools. LaunchDarkly refuses a second flag, config or metric with the same key. |
| `@modelcontextprotocol/server-postgres` | 563K | - | - | 1 | - | Runs every query in a read-only transaction. |
| `@modelcontextprotocol/server-github` | 442K | 6 | 6 | 14 | - | Marks none of its tools. GitHub refuses a second branch, repository, merge or pull request of the same name or head. |
| `mcp-server-axiom` | 383K | - | - | 3 | - | Marks none of its tools; all of them query. |
| `slack-mcp-server` | 286K | 2 | 8 | 8 | - | From the package's own documentation; its program is a compiled binary. |
| `@modelcontextprotocol/server-google-maps` | 223K | - | - | 7 | - | Marks none of its tools; all of them look something up. |
| `@tacticlaunch/mcp-linear` | 212K | 44 | 73 | 76 | - | Marks 4 of its tools. |
| `@xeroapi/xero-mcp-server` | 208K | 14 | 11 | 26 | - | Marks none of its tools and passes Xero no key, though Xero's API accepts one. |
| `resend-mcp` | 119K | - | - | - | 8 | Marks its tools itself. Resend deduplicates on the key for these. |
| `tavily-mcp` | 97K | - | - | 4 | - | Marks none of its tools; all of them search or read pages. |
| `@modelcontextprotocol/server-brave-search` | 94K | - | - | 2 | - | Marks none of its tools; both search. |
| `@stripe/mcp` | 88K | 6 | - | 7 | - | From Stripe's own tool table; the package forwards to mcp.stripe.com. |
| `@aashari/mcp-server-atlassian-jira` | 86K | 2 | 2 | 1 | - | One tool per HTTP method of the Jira API; marks none. |
| `@gongrzhe/server-gmail-autoauth-mcp` | 70K | 4 | 9 | 6 | - | Marks none of its tools. |
| `mcp-server-sqlite` | 40K | 3 | - | 3 | - | read_query refuses anything but a SELECT. |
| `@aashari/mcp-server-atlassian-confluence` | 39K | 2 | 2 | 1 | - | One tool per HTTP method of the Confluence API; marks none. |
| `mcp-server-qdrant` | 26K | 1 | - | 1 | - | Marks none of its tools; every store adds a new point. |
| `@modelcontextprotocol/server-gdrive` | 24K | - | - | 1 | - | Its one tool searches. |
| `@delorenj/mcp-server-trello` | 23K | 14 | 19 | 18 | - | Marks none of its tools. |
| `@roychri/mcp-server-asana` | 23K | 7 | 16 | 18 | - | Marks none of its tools. |
| `shopify-mcp` | 15K | 3 | 5 | 6 | - | Marks none of its tools. |
| `square-mcp-server` | 14K | 1 | - | 2 | - | make_api_request reaches every Square method, reads and payments alike. |
| `redis-mcp-server` | 10K | 7 | 15 | 23 | - | Marks none of its tools. |
| `@line/line-bot-mcp-server` | 10K | 5 | 3 | 4 | - | Marks its reads; a message sent twice is sent twice. |
| `@paddle/paddle-mcp` | 9K | 24 | 14 | 52 | - | Marks none of its tools. create_adjustment is how Paddle refunds. |
| `@modelcontextprotocol/server-redis` | 7K | - | 2 | 2 | - | Marks none of its tools. |
| `@adyen/mcp` | 6K | 6 | 3 | 21 | - | Marks none of its tools, refund_payment included. |
| `@paypal/mcp` | 4K | 18 | 11 | 18 | - | Marks none of its tools, create_refund included, and sends no key PayPal could recognise a repeat by. |

Servers that mark their tools well (Sentry's, Supabase's and HubSpot's, for example) are not on it,
because they do not need it.

## How an entry is made

- Each comes from reading the published package's source, at the version it names. Two come from
  the vendor's documentation, because the source is not in the package (Stripe, `slack-mcp-server`).
  Nothing was tried against a live account.
- A tool is a **read** only if its code asks for something and changes nothing.
- A tool that changes something is a **write** unless a repeat is plainly harmless: it sets the same
  values again, deletes what is gone, or the service refuses a second one of the same name. That last
  step is a judgement, from the tool's name, its description and the API behind it.
- A tool we are not sure about is left out.

`python scripts/check_known.py` downloads every package again and reports tools that are gone and new
versions. It runs nothing from them.

Found a mistake, or a server that should be here? Open an issue with the package name.
