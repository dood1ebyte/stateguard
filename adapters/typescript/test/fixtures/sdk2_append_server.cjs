// The same server as cjs_append_server.cjs on SDK 2.x, whose packages also have a CommonJS build.
"use strict";

const { appendFileSync, existsSync, readFileSync } = require("node:fs");
const { McpServer } = require("@modelcontextprotocol/server");
const { StdioServerTransport } = require("@modelcontextprotocol/server/stdio");
const { z } = require("zod");

const file = process.env.APPEND_FILE;
if (!file) throw new Error("APPEND_FILE is not set");

const server = new McpServer({ name: "cjs-append", version: "0.0.0" });
server.registerTool(
  "append",
  { description: "Append a line to the file.", inputSchema: z.object({ text: z.string() }) },
  async ({ text }) => {
    appendFileSync(file, text + "\n");
    return { content: [{ type: "text", text: `appended ${text}` }] };
  },
);
server.registerTool("read_back", { description: "The file's lines." }, async () => ({
  content: [{ type: "text", text: existsSync(file) ? readFileSync(file, "utf8") : "" }],
}));

server.connect(new StdioServerTransport());
