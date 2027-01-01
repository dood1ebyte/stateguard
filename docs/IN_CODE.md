# Agents built in code

`stateguard install` covers the servers in a project's MCP configs. If your own program starts the
servers, or connects to them, use this page. From version 0.6.0.

## Python

```bash
pip install sguard
```

Put `guarded()` around what you give your agent kit today. It returns the same kind of thing, with
StateGuard in front of the server.

```python
from stateguard import guarded

server = guarded({"command": "npx", "args": ["-y", "some-mcp-server"], "env": {"API_KEY": key}})
```

| Kit | Before | After |
|---|---|---|
| Official SDK | `stdio_client(params)` | `stdio_client(guarded(params))` |
| OpenAI Agents SDK | `MCPServerStdio(params={...})` | `MCPServerStdio(params=guarded({...}))` |
| LangChain | `MultiServerMCPClient({"shop": {...}})` | `MultiServerMCPClient(guarded({"shop": {...}}))` |
| Pydantic AI | `MCPToolset({"mcpServers": {...}})` | `MCPToolset(guarded({"mcpServers": {...}}))` |
| Google ADK | `StdioConnectionParams(server_params=params)` | `StdioConnectionParams(server_params=guarded(params))` |
| AutoGen | `McpWorkbench(params)` | `McpWorkbench(guarded(params))` |
| CrewAI | `MCPServerAdapter(params)` | `MCPServerAdapter(guarded(params))` |
| smolagents | `MCPClient(params)` | `MCPClient(guarded(params))` |

`params` is that kit's `StdioServerParameters` or `StdioServerParams`. A kit that takes the command and
its arguments one by one works too: `Server(**guarded({"command": ..., "args": [...]}))`.

We tried each of these on 2027-01-02, with a practice shop that makes a refund and then loses the answer,
and asked for the refund twice through the kit. Without `guarded()` there were two refunds in all
eight; with it, one in all eight. [The script](../benchmarks/agent-kits/README.md).

### A server with a URL

StateGuard makes the connection, so the kit sees a server that it starts. Use the kit's class for
those, also where you had its HTTP class before:

```python
MCPServerStdio(params=guarded({"url": "https://shop.example/mcp", "headers": {"Authorization": token}}))
```

If the server wants a sign-in in the browser, run `stateguard login URL` once on that machine.

### Say what the tools do

StateGuard goes by what a server says about its tools and by its own record of popular servers. For
your own server, or one that says nothing, say it here:

```python
guarded(params, writes=["create_refund"], reads=["find_orders"], write_keys={"create_refund": "request_id"})
```

`write_keys` is for an argument with which the service promises to do a request only once. Any other
option of `stateguard guard` goes in `options=["--no-hold-near"]`. `stateguard guard --help` lists them.

### What it does not do

- It refuses what it cannot guard, with an error that says why: a server that runs inside your program, a
  WebSocket, a connection with your own HTTP client or sign-in object.
- It covers MCP servers. Plain functions that you give an agent as tools do not pass through it.
- It adds a process for each server: see [what it costs](../benchmarks/overhead/README.md).

## TypeScript, and everything else

Any program that starts an MCP server can start StateGuard instead. It needs
[uv](https://docs.astral.sh/uv/) on the machine:

```ts
const guarded = ({ command, args = [], ...rest }) => ({
  ...rest,
  command: "uvx",
  args: ["--from", "sguard", "stateguard", "guard", "--", command, ...args],
});

new StdioClientTransport(guarded({ command: "npx", args: ["-y", "some-mcp-server"] }));
```

Write `sguard==` and a version to stay on one. A URL goes in the place of the command, with the request
headers in the environment variable `STATEGUARD_HEADERS`, one `Name: value` per line.

The MCP libraries pass only a few environment variables on to a server. To keep `DO_NOT_TRACK` or
`STATEGUARD_ACTIVITY=off`, put them in its `env` (Python's `guarded()` does that for you). The same goes
for `STATEGUARD_MEMORY`, the address of [a memory that several computers share](SHARED_MEMORY.md).
