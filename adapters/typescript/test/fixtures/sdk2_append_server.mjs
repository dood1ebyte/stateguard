// The same server as sdk2_append_server.cjs, as an ES module served by `serveStdio`, SDK 2.x's
// entry point: one McpServer per connection, built by a factory (protocol 2026-07-28 included).
import { appendFileSync, existsSync, readFileSync } from "node:fs";

import { McpServer } from "@modelcontextprotocol/server";
import { serveStdio } from "@modelcontextprotocol/server/stdio";
import { z } from "zod";

const file = process.env.APPEND_FILE;
if (!file) throw new Error("APPEND_FILE is not set");

serveStdio(() => {
  const server = new McpServer({ name: "sdk2-append", version: "0.0.0" });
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
  return server;
});
