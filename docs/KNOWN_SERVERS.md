# The servers StateGuard already knows

An agent that got no answer from a tool has to know one thing before it tries again: did the tool
change something? MCP servers can say so (`readOnlyHint` and the other annotations). Many popular
ones do not. PayPal's has 47 tools, `create_refund` among them, and marks none.

StateGuard keeps a record of such servers: 91 servers and 3201 tools so far, GitHub's, Notion's and
Atlassian's own among them. The packages alone have about 23 million downloads a month, build machines included. A
server run through `stateguard guard` is looked up in it by its package, container or address, so
nobody has to declare anything.

```
stateguard known              # every server on record
stateguard known paypal       # each of its tools
```

## What it does with it

| On record as | What StateGuard does |
|---|---|
| **write**: a repeat does it again | While nobody can know what the first call did, an identical one is not sent. The agent is told that the first may have run, and where to look. Once it has looked, the repeat goes through. A look at another order does not count. |
| **write with a key**: the provider deduplicates on an argument | The repeat is sent with the first call's key, so the provider answers with the first result, or does it now if it never ran. Only if the running server's tool has that argument. If the agent had put another value there, such as a new refund number, the answer tells it which one was sent. |
| **repeatable**: a repeat changes nothing more, or is refused | Nothing. A repeat goes through. |
| **read** | A call that got no answer is asked again. |
| not on record | What the server marks counts. If it marks nothing, a tool whose name says that it makes something (`create_ticket`, `send_email`) is treated as a write. Otherwise nothing, unless you declare it. |

For 580 of the writes the record also names the tool of the same server that shows whether the call
ran, from what the agent already knows: a refund's own id is lost with the answer, so for PayPal's
`create_refund` it is `get_order`, whose answer lists the order's refunds. When a call may have run,
the message to the agent names that tool, if the running server lists it. Where a server has no such
tool, as Adyen's has none for a refund, nothing is named.

Some servers put most of their tools behind a few that run them: Atlassian's `executeWrite` is told
which tool to run. StateGuard goes by the tool inside. A new Jira comment is held, the same edit of an
issue is not, and the message says to use `listJiraIssueComments` through `executeRead`. If the tool
inside is not on record, the outer one decides.

Nobody can know what a call did when it got no answer, and also when the answer says that the
*service's* reply was lost. PayPal's server passes that on as an ordinary result with the text
`{"ok":false,"code":"PAYPAL_API_NO_RESPONSE","message":"socket hang up"}`. The refund may have been
made. StateGuard recognises such texts (a closed connection, a timeout, a status 500, 502, 504 or
524) and errors that give no reason at all ("Internal server error", or "Error executing tool
create_refund", which is what the official Python SDK makes of a tool that crashed), adds a line that says so, and holds a repeat until the agent has called the tool that shows it,
or for two minutes. A refused connection or an unknown host is not one of them: nothing was sent. For
20 servers the look-up goes through a search, which may not have it yet; there only the two minutes
count.

A client that stops waiting, as those with a short timeout do, may be answered too late. If it said
that it gave up (`notifications/cancelled`), an identical call then gets the first call's answer
instead of running again.

A call need not be identical to count as a repeat. While nobody knows what the first call did, one that
differs only in a field that belongs to the try (`idempotency_key`, `client_token`, `sent_at`), in its
`reason`, or in how a value is written is held too, and the message names the field. A `request_id`
counts as such a field if the server describes it that way, or leaves it open and the id looks made up
for the call. Where the server calls it "the access request's ID", it is what the call is about.

The same holds after a restart. A session that repeats a call of an earlier session, one that was cut
off or that got a good answer less than two minutes ago, is told so first. Clicks, key presses and
other tools that are not on record are held only if nobody saw the answer.

What you declare (`--writes`, `--reads`, `--write-key`) wins over everything. What the server says
about its own tools wins over the record, except where it is known to be wrong: Notion's server
marks its two searches as destructive.

## The record

### Vendors' own servers

Reached at a URL, or run as a program or a container, so there is no download count.

| Vendor | Known as | Writes | Repeatable | Reads | Keys | |
|---|---|---|---|---|---|---|
| GitHub | `ghcr.io/github/github-mcp-server`, `api.githubcopilot.com/mcp` | 18 | 49 | - | - | Marks its tools itself, and marks nearly every write as not repeatable, a new title or a star included. |
| Razorpay | `razorpay/mcp`, `mcp.razorpay.com` | 10 | 8 | - | 1 | Marks every write as destructive. Razorpay makes one refund per idempotency_key; the hosted server has no refunds. |
| Atlassian | `mcp.atlassian.com` | 61 | 69 | 181 | - | From Atlassian's own tool list. Most tools run through executeRead, executeWrite or executeDestructive; what counts is the tool inside. |
| Notion | `mcp.notion.com` | 15 | 15 | 36 | - | From Notion's own tool list. Setting the same reaction twice changes nothing, it says. |
| Asana | `mcp.asana.com` | 11 | 5 | 26 | - | From Asana's own tool reference. |
| Intercom | `mcp.intercom.com`, `mcp.eu.intercom.com` | 3 | 2 | 16 | - | From Intercom's own tool reference. |

The hosted servers of Sentry (`mcp.sentry.dev`), Supabase (`mcp.supabase.com`), Stripe
(`mcp.stripe.com`), PayPal (`mcp.paypal.com`) and monday.com (`mcp.monday.com`) are looked up in their
packages' entries below.

### Packages

Downloads are per month, December 2026.

| Server | Downloads | Writes | Repeatable | Reads | Keys | |
|---|---|---|---|---|---|---|
| `@processon/mcp-server-processon-node` | 5.7M | 1 | - | 1 | - | Marks none of its tools. |
| `@notionhq/notion-mcp-server` | 1.8M | - | - | 2 | - | Marks every tool that is not a GET as destructive, its searches included. |
| `@modelcontextprotocol/server-gitlab` | 1.6M | 4 | 3 | 2 | - | Marks none of its tools. GitLab refuses a second branch, project or open merge request of the same name or source. |
| `mcp-atlassian` | 1.5M | 12 | 2 | - | - | Marks its reads, and marks its create tools only as not destructive, which says nothing about a repeat. |
| `@cnbcool/mcp-server` | 1.5M | 4 | 15 | 21 | - | Marks none of its tools. |
| `@sentry/mcp-server` | 1.0M | 13 | - | - | - | Marks its tools itself, and well. |
| `@zereight/mcp-gitlab` | 815K | 78 | 66 | 145 | - | Marks its reads and its deletions, not the tools that create something. |
| `@modelcontextprotocol/server-slack` | 794K | 2 | 1 | 5 | - | Marks none of its tools. |
| `@supabase/mcp-server-supabase` | 711K | 6 | 3 | - | - | Marks its tools itself. |
| `@launchdarkly/mcp-server` | 666K | 9 | 6 | 15 | - | Marks none of its tools. LaunchDarkly refuses a second flag, config or metric with the same key. |
| `@modelcontextprotocol/server-postgres` | 563K | - | - | 1 | - | Runs every query in a read-only transaction. |
| `@modelcontextprotocol/server-github` | 442K | 6 | 6 | 14 | - | Marks none of its tools. GitHub refuses a second branch, repository, merge or pull request of the same name or head. |
| `mcp-server-axiom` | 383K | - | - | 3 | - | Marks none of its tools; all of them query. |
| `slack-mcp-server` | 286K | 2 | 8 | 8 | - | From the package's own documentation; its program is a compiled binary. |
| `creem` | 285K | 18 | 31 | 47 | 5 | Marks none of its tools. Takes a key for customer credits; a refund is always for the full rest, so a second one finds nothing. |
| `@hubspot/mcp-server` | 269K | 2 | 5 | 14 | - | Marks its tools, but its updates as if a repeat changed more. |
| `@modelcontextprotocol/server-google-maps` | 223K | - | - | 7 | - | Marks none of its tools; all of them look something up. |
| `@tacticlaunch/mcp-linear` | 212K | 44 | 73 | 76 | - | Marks 4 of its tools. |
| `@xeroapi/xero-mcp-server` | 208K | 14 | 11 | 26 | - | Marks none of its tools and passes Xero no key, though Xero's API accepts one. |
| `email-mcp-pro` | 201K | 1 | 2 | 4 | - | Marks none of its tools, send_email included. |
| `chroma-mcp` | 200K | - | 7 | 6 | - | Marks none of its tools. Refuses a document id or collection name it already has. |
| `n8n-mcp` | 196K | 3 | 3 | 14 | - | Marks its tools. Those that do several things, by an argument, are not on record. |
| `@zencoderai/slack-mcp-server` | 179K | 2 | 1 | 5 | - | Marks none of its tools. |
| `@infimind/image-mcp-cli` | 162K | 14 | - | 3 | - | Marks none of its tools; every task it creates or submits is a new job. |
| `@vantasdk/vanta-mcp-server` | 151K | - | - | 45 | - | Marks none of its tools; all of them look something up. |
| `@currents/mcp` | 144K | 10 | 13 | 30 | - | Marks its tools itself. |
| `elevenlabs-mcp` | 134K | 5 | - | - | - | Marks its reads and phone calls; what it creates only as not destructive. |
| `backlog-mcp-server` | 127K | 11 | 17 | 41 | - | Marks its tools itself. Nulab's Backlog. |
| `@apify/actors-mcp-server` | 121K | 11 | 9 | 25 | - | Marks its tools itself. Every run of an Actor costs, and is a new one. |
| `resend-mcp` | 119K | - | - | - | 8 | Marks its tools itself. Resend deduplicates on the key for these. |
| `@winor30/mcp-server-datadog` | 115K | 1 | 3 | 17 | - | Marks none of its tools. |
| `tavily-mcp` | 97K | - | - | 4 | - | Marks none of its tools; all of them search or read pages. |
| `@modelcontextprotocol/server-brave-search` | 94K | - | - | 2 | - | Marks none of its tools; both search. |
| `@circleci/mcp-server-circleci` | 93K | - | - | 7 | - | Marks its writes; these are the reads it leaves unmarked. |
| `office-word-mcp-server` | 92K | 14 | 14 | - | - | Marks its reads and deletes, and leaves its other writes unmarked. |
| `@stripe/mcp` | 88K | 6 | - | 7 | - | From Stripe's own tool table; the package forwards to mcp.stripe.com. |
| `@aashari/mcp-server-atlassian-jira` | 86K | 2 | 2 | 1 | - | One tool per HTTP method of the Jira API; marks none. |
| `@thirdstrandstudio/mcp-figma` | 85K | 2 | 5 | 24 | - | Marks none of its tools. |
| `@larksuiteoapi/lark-mcp` | 79K | 13 | 5 | 15 | 8 | Marks none of its tools; its presets are on record. Lark deduplicates on these ids. |
| `mcp-server-kubernetes` | 73K | 7 | 8 | 6 | - | Marks its reads and, all alike, the rest. A pod that is deleted by its label or comes back under its name is deleted again by a repeat. |
| `@gongrzhe/server-gmail-autoauth-mcp` | 70K | 4 | 9 | 6 | - | Marks none of its tools. |
| `@tiberriver256/mcp-server-azure-devops` | 69K | 17 | 19 | 68 | - | Marks its tools itself. Its batch update can carry comments, and a repeat adds them again. |
| `@google-cloud/cloud-run-mcp` | 66K | 4 | - | 4 | - | Marks none of its tools. Every deploy makes a new revision. |
| `mcp-email` | 64K | 1 | 2 | 4 | - | Marks none of its tools, send_email included. |
| `@ory/mcp-server` | 61K | 13 | 15 | 19 | - | Marks none of its tools. |
| `douyinpay_mcp` | 59K | 2 | 1 | 2 | 1 | Marks none of its tools. Douyin Pay refunds one refundNo only once. |
| `@qase/mcp-server` | 59K | 20 | 31 | 7 | - | Marks its tools itself. |
| `@phantom/mcp-server` | 57K | 12 | 6 | 11 | - | Marks its tools. With a blockchain transfer there is nothing to cancel, and no tool lists the transfers that were made. |
| `@piotr-agier/google-drive-mcp` | 56K | 42 | 48 | - | - | Marks its reads, and leaves the rest unmarked on purpose. Sharing a file twice changes nothing: it looks for the permission first. |
| `argocd-mcp` | 52K | 2 | 3 | 11 | - | Marks none of its tools. |
| `@discourse/mcp` | 51K | 20 | 26 | 32 | - | Marks some of its tools, but not those that write a post, a topic or a message. |
| `@todoist/mcp` | 48K | 11 | 16 | 25 | - | Marks its tools, but its updates as if a repeat changed more. Completing a recurring task twice completes two of its dates. |
| `@atlassian-dc-mcp/jira` | 47K | 6 | 9 | 8 | - | Marks none of its tools. |
| `@fanyangmeng/ghost-mcp` | 43K | 8 | 17 | 17 | - | Marks none of its tools. |
| `@shortcut/mcp` | 43K | 11 | 14 | 31 | - | Marks every tool that is not a read as if a repeat changed more, its updates included. |
| `mcp-server-sqlite` | 40K | 3 | - | 3 | - | read_query refuses anything but a SELECT. |
| `snowflake-labs-mcp` | 40K | - | 3 | 9 | - | Marks none of its tools. run_snowflake_query runs any SQL it is given, so it stays undecided. |
| `@atlassian-dc-mcp/confluence` | 39K | 3 | 3 | 4 | - | Marks none of its tools. |
| `bitbucket-mcp` | 39K | 6 | 17 | 26 | - | Marks none of its tools, runPipeline included. |
| `@aashari/mcp-server-atlassian-confluence` | 39K | 2 | 2 | 1 | - | One tool per HTTP method of the Confluence API; marks none. |
| `alpaca-mcp-server` | 38K | - | - | - | 3 | Marks its tools itself. Alpaca rejects a second order with the same client_order_id. |
| `@runpod/mcp-server` | 38K | 18 | - | - | 2 | Marks its tools. Pods and endpoints cost money from the moment they exist; for these two Runpod takes a key, for 24 hours. |
| `@instantdb/mcp` | 36K | - | 3 | 4 | - | Marks none of its tools. A transaction names the ids of what it writes, so the same one again writes the same. |
| `@tsmztech/mcp-server-salesforce` | 35K | 2 | 5 | - | - | Marks its reads and leaves its writes unmarked. |
| `@atlassian-dc-mcp/bitbucket` | 33K | 5 | 6 | 20 | - | Marks none of its tools. |
| `@junjan/jira-server-mcp` | 33K | 2 | - | 7 | - | Marks none of its tools. |
| `@contentful/mcp-server` | 32K | 20 | 34 | 51 | - | Marks its tools, but its updates and deletions as if a repeat changed more. |
| `@alipay/mcp-server-alipay` | 29K | 4 | - | 2 | 1 | Marks none of its tools. Alipay refunds one outRequestNo only once. |
| `mcp-server-qdrant` | 26K | 1 | - | 1 | - | Marks none of its tools; every store adds a new point. |
| `@modelcontextprotocol/server-gdrive` | 24K | - | - | 1 | - | Its one tool searches. |
| `canvas-mcp-server` | 24K | 11 | 4 | 39 | - | Marks none of its tools. submit_grade posts its comment again. |
| `@delorenj/mcp-server-trello` | 23K | 14 | 19 | 18 | - | Marks none of its tools. |
| `@roychri/mcp-server-asana` | 23K | 7 | 16 | 18 | - | Marks none of its tools. |
| `@mondaydotcomorg/monday-api-mcp` | 19K | 25 | 6 | - | - | Marks its tools itself, and well. |
| `shopify-mcp` | 15K | 3 | 5 | 6 | - | Marks none of its tools. |
| `square-mcp-server` | 14K | 1 | - | 2 | - | make_api_request reaches every Square method, reads and payments alike. |
| `mcp-server-docker` | 13K | 3 | 6 | - | - | Marks its reads and deletes; its other tools only as not destructive. |
| `redis-mcp-server` | 10K | 7 | 15 | 23 | - | Marks none of its tools. |
| `@line/line-bot-mcp-server` | 10K | 5 | 3 | 4 | - | Marks its reads; a message sent twice is sent twice. |
| `@paddle/paddle-mcp` | 9K | 24 | 14 | 52 | - | Marks none of its tools. create_adjustment is how Paddle refunds. |
| `@modelcontextprotocol/server-redis` | 7K | - | 2 | 2 | - | Marks none of its tools. |
| `@adyen/mcp` | 6K | 6 | 3 | 21 | - | Marks none of its tools, refund_payment included. |
| `meta-ads-mcp` | 5K | 10 | 5 | 24 | - | Marks none of its tools, though most of its writes decide what an ad account spends. |
| `@paypal/mcp` | 4K | 18 | 11 | 18 | - | Marks none of its tools, create_refund included, and sends no key PayPal could recognise a repeat by. |
| `metatrader-mcp-server` | 1K | 6 | 6 | 13 | - | Marks none of its tools, its trading orders included. |

A server that marks its tools well needs no entry for that. The ones of GitHub, Sentry, Supabase and
monday.com are here because of what markings cannot say: which tool shows whether a call ran. A dash
under Reads means that the server marks its reads itself.

## How an entry is made

- Each comes from reading the published package's source, at the version it names. Six come
  from the vendor's own documentation, because the source is not public (Stripe, Atlassian, Notion,
  Asana, Intercom, `slack-mcp-server`).
  Nothing was tried against a live account.
- A tool is a **read** only if its code asks for something and changes nothing.
- A tool that changes something is a **write** unless a repeat is plainly harmless: it sets the same
  values again, deletes what is gone, or the service refuses a second one of the same name. That last
  step is a judgement, from the tool's name, its description and the API behind it.
- A **key** is on record only where the package itself or the provider's documentation says that a
  second request with the same value is not carried out again
  ([Alipay](https://opendocs.alipay.com/open/f60979b3_alipay.trade.refund),
  [Douyin Pay](https://pay.douyinpay.com/wiki/639fd48f17c2f3021d237f61/65bf8d013ba7e102fb44d69e),
  [Razorpay](https://razorpay.com/docs/api/refunds/normal-refunds-idempotent)).
- The tool that shows whether a call ran is chosen by the inputs and descriptions in the source. It
  must work without the id that got lost. None of them was tried.
- A tool we are not sure about is left out.

`python scripts/check_known.py` downloads every package again and reports tools that are gone and new
versions. It runs nothing from them. It is run every week.

Found a mistake, or a server that should be here?
[Tell us which](https://github.com/dood1ebyte/stateguard/issues/new?template=mcp-server.yml).
