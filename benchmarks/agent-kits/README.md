# One line in eight agent kits

A program starts the practice shop through its agent kit and asks for a refund. The shop makes it, and
its answer is an error that gives no reason. The program asks again, with a new request id.

Run on 2027-01-02. Refunds made for that one order:

| Kit | Version | As it is | With `guarded()` |
|---|---|---|---|
| Official SDK | mcp 1.30.0 | 2 | 1 |
| OpenAI Agents SDK | openai-agents 0.30.0 | 2 | 1 |
| LangChain | langchain-mcp-adapters 0.3.2 | 2 | 1 |
| Pydantic AI | pydantic-ai-slim 2.85.0, mcp 2.4.1 | 2 | 1 |
| Google ADK | google-adk 2.17.1, mcp 1.30.0 | 2 | 1 |
| AutoGen | autogen-ext 0.7.5, mcp 1.30.0 | 2 | 1 |
| CrewAI | crewai-tools 1.15.56, mcp 1.30.0 | 2 | 1 |
| smolagents | smolagents 1.26.2, mcp 1.30.0 | 2 | 1 |

What the one line looks like in each: [docs/IN_CODE.md](../../docs/IN_CODE.md).

## What this does not show

- **A fault of these kits.** They pass on what the server answers. Nothing in MCP tells them that the
  refund was made.
- **What an agent would do.** There is no model here: the program always asks a second time.
  [exam](../exam/README.md) and [retrying-agent](../retrying-agent/README.md) are about that.
- **The rest of a kit.** One connection, one tool, one run each. With Google ADK the call goes through its
  session, one step below its tools.

## Reproduction

```bash
pip install 'sguard>=0.6.0' openai-agents          # or the packages of another kit
python benchmarks/agent-kits/run.py openai_agents --plain
python benchmarks/agent-kits/run.py openai_agents
```

No model, no account. The names of the kits: `sdk`, `openai_agents`, `langchain`, `pydantic_ai`,
`google_adk`, `autogen`, `crewai`, `smolagents`. AutoGen and Google ADK needed `mcp<2` when we ran this.
