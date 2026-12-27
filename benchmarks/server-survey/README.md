# 56 popular MCP servers: do they say whether a repeat is safe?

The data behind [Is it safe to ask again?](../../docs/articles/is-it-safe-to-ask-again.md), read on 27 December 2026.

## How the servers were chosen

1. npm's search for MCP keywords, sorted by the downloads of the last month.
2. Kept: servers for a named online service with named tools that can change something there, and more than 50,000
   downloads.
3. Left out: SDKs, frameworks and proxies; servers that only read; servers that only touch the local machine; servers
   whose only write is "run any command" or "run any query"; packages that only download a binary; a second package of
   the same server or vendor.

npm's search does not find every package (`@stripe/mcp`, for one), so this is not a complete ranking. Downloads
include build machines.

## What was noted

From the text of the published package, at the version named. Nothing was run.

- **Changes marked**: do the tools that change something carry `readOnlyHint: false` or `destructiveHint`?
- **Repeat marked**: do those tools carry `idempotentHint`, `true` or `false`?
- **Key**: does any tool take an idempotency key?
- **On record**: are its tools in [StateGuard's record](../../docs/KNOWN_SERVERS.md)?

"Nearly all" and "some" are judgements. Whether a mark is right was not checked against the service.
`@piotr-agier/google-drive-mcp` counts as "some": it marks its reads, and leaves the rest unmarked on purpose.
`argocd-mcp` has the marks in its source, but not in the version on npm.

| | all or nearly all | some | none |
|---|---|---|---|
| Changes marked | 34 | 5 | 17 |
| Repeat marked | 20 | 11 | 25 |

## The list

| Server | Version | Downloads a month | Changes marked | Repeat marked | Key | On record |
|---|---|---|---|---|---|---|
| `@processon/mcp-server-processon-node` | 1.0.10 | 5.7M | **none** | **none** |  | yes |
| `@notionhq/notion-mcp-server` | 2.7.0 | 1.8M | all or nearly all | **none** |  | yes |
| `@hostinger/mcp` | 13.1.1 | 1.7M | all or nearly all | all or nearly all |  |  |
| `mongodb-mcp-server` | 3.6.0 | 1.6M | all or nearly all | **none** |  |  |
| `@cnbcool/mcp-server` | 0.6.7 | 1.5M | **none** | **none** |  | yes |
| `@sentry/mcp-server` | 4.9.0 | 1.1M | all or nearly all | some |  | yes |
| `@zereight/mcp-gitlab` | 3.5.3 | 815K | some | **none** |  | yes |
| `@azure-devops/mcp` | 2.11.1 | 752K | all or nearly all | all or nearly all |  |  |
| `@supabase/mcp-server-supabase` | 0.23.0 | 745K | all or nearly all | all or nearly all |  | yes |
| `@launchdarkly/mcp-server` | 0.7.2 | 666K | **none** | **none** |  | yes |
| `firecrawl-mcp` | 3.47.0 | 571K | all or nearly all | some |  |  |
| `@netlify/mcp` | 1.23.0 | 464K | all or nearly all | all or nearly all |  |  |
| `@softeria/ms-365-mcp-server` | 0.208.1 | 450K | all or nearly all | **none** |  |  |
| `@hubspot/mcp-server` | 0.4.0 | 287K | all or nearly all | all or nearly all |  |  |
| `creem` | 2.7.0 | 285K | **none** | **none** | yes | yes |
| `@transcend-io/mcp` | 2.7.3 | 219K | all or nearly all | all or nearly all |  |  |
| `@xeroapi/xero-mcp-server` | 0.0.18 | 217K | **none** | **none** |  | yes |
| `netsapiens-mcp` | 3.5.0 | 215K | all or nearly all | some |  |  |
| `n8n-mcp` | 2.109.0 | 213K | all or nearly all | some |  |  |
| `@tacticlaunch/mcp-linear` | 1.4.6 | 212K | some | some |  | yes |
| `email-mcp-pro` | 1.0.2 | 201K | **none** | **none** |  | yes |
| `@serdnaley/metabase-mcp` | 0.5.0 | 189K | all or nearly all | all or nearly all |  |  |
| `@zencoderai/slack-mcp-server` | 0.0.1 | 179K | **none** | **none** |  | yes |
| `@infimind/image-mcp-cli` | 1.0.9 | 162K | **none** | **none** |  | yes |
| `@currents/mcp` | 2.9.0 | 158K | all or nearly all | all or nearly all |  |  |
| `@browserstack/mcp-server` | 2.12.0 | 141K | all or nearly all | all or nearly all |  |  |
| `backlog-mcp-server` | 0.26.1 | 141K | all or nearly all | all or nearly all |  |  |
| `freee-mcp` | 0.43.0 | 140K | all or nearly all | some |  |  |
| `@apify/actors-mcp-server` | 0.25.3 | 127K | all or nearly all | all or nearly all |  |  |
| `@winor30/mcp-server-datadog` | 1.8.0 | 115K | **none** | **none** |  | yes |
| `@spacefast/mcp` | 0.19.0 | 114K | all or nearly all | some | yes |  |
| `@productbrain/mcp` | 0.0.1-beta.18972 | 104K | all or nearly all | some |  |  |
| `fettle-mcp` | 2.8.0 | 95K | all or nearly all | all or nearly all |  |  |
| `mcp-server-kubernetes` | 4.2.5 | 93K | some | **none** |  |  |
| `@circleci/mcp-server-circleci` | 0.21.0 | 93K | all or nearly all | **none** |  | yes |
| `@aashari/mcp-server-atlassian-jira` | 3.3.1 | 86K | **none** | **none** |  | yes |
| `@thirdstrandstudio/mcp-figma` | 0.7.0 | 85K | **none** | **none** |  | yes |
| `@smartbear/mcp` | 0.48.0 | 82K | some | some |  |  |
| `@taiga-ai/mcp-server` | 0.56.0 | 79K | all or nearly all | all or nearly all |  |  |
| `@larksuiteoapi/lark-mcp` | 0.5.1 | 79K | **none** | **none** | yes | yes |
| `@cloudbase/cloudbase-mcp` | 2.40.0 | 73K | all or nearly all | all or nearly all |  |  |
| `@phantom/mcp-server` | 1.2.14 | 73K | all or nearly all | **none** |  |  |
| `@tiberriver256/mcp-server-azure-devops` | 0.2.11 | 71K | all or nearly all | all or nearly all |  |  |
| `@gongrzhe/server-gmail-autoauth-mcp` | 1.1.11 | 70K | **none** | **none** |  | yes |
| `@qase/mcp-server` | 4.3.0 | 67K | all or nearly all | all or nearly all |  |  |
| `@google-cloud/cloud-run-mcp` | 1.14.0 | 66K | **none** | **none** |  | yes |
| `mcp-email` | 1.0.1 | 64K | **none** | **none** |  | yes |
| `@meshy-ai/meshy-mcp-server` | 0.7.0 | 61K | all or nearly all | all or nearly all |  |  |
| `douyinpay_mcp` | 1.0.0 | 59K | **none** | **none** | yes | yes |
| `@sellable/mcp` | 0.1.1217 | 59K | all or nearly all | all or nearly all | yes |  |
| `@tableau/mcp-server` | 8.2.4 | 58K | all or nearly all | all or nearly all |  |  |
| `@aventurevc/mcp-server` | 0.8.695 | 57K | all or nearly all | some |  |  |
| `@piotr-agier/google-drive-mcp` | 3.1.0 | 56K | some | **none** |  | yes |
| `argocd-mcp` | 0.9.0 | 52K | **none** | **none** |  | yes |
| `@shortcut/mcp` | 0.25.0 | 51K | all or nearly all | all or nearly all |  |  |
| `@discourse/mcp` | 0.4.1 | 50K | all or nearly all | some |  |  |

The same as data: [servers.jsonl](servers.jsonl). Something wrong, or changed since?
[Tell us](https://github.com/dood1ebyte/stateguard/issues/new?template=mcp-server.yml).
