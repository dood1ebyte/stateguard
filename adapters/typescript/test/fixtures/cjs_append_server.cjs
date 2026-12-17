// A minimal MCP server written in CommonJS, the way @adyen/mcp is built: it `require`s the SDK, so
// Node loads the SDK's CJS build, whose Server is a different class from the ESM one. One write tool,
// `append`, appends its text to the file named by APPEND_FILE; `read_back` returns that file.
"use strict";

const { appendFileSync, existsSync, readFileSync } = require("node:fs");
const { McpServer } = require("@modelcontextprotocol/sdk/server/mcp.js");
const { StdioServerTransport } = require("@modelcontextprotocol/sdk/server/stdio.js");
const { z } = require("zod");

const file = process.env.APPEND_FILE;
if (!file) throw new Error("APPEND_FILE is not set");

const server = new McpServer({ name: "cjs-append", version: "0.0.0" });
server.registerTool(
  "append",
  { description: "Append a line to the file.", inputSchema: { text: z.string() } },
  async ({ text }) => {
    appendFileSync(file, text + "\n");
    return { content: [{ type: "text", text: `appended ${text}` }] };
  },
);
server.registerTool("read_back", { description: "The file's lines." }, async () => ({
  content: [{ type: "text", text: existsSync(file) ? readFileSync(file, "utf8") : "" }],
}));

server.connect(new StdioServerTransport());
