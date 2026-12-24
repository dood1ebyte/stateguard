/**
 * The SDK adapter on SDK 2.x (`@modelcontextprotocol/server` 2.6.0): a real
 * `McpServer`, driven by the official 2.x `Client`, over the in-memory
 * transport (protocol 2025-11-25 and before) and over HTTP (2026-07-28).
 */

import assert from "node:assert/strict";
import { join } from "node:path";
import { describe, test } from "node:test";

import { Client, InMemoryTransport, StreamableHTTPClientTransport } from "@modelcontextprotocol/client";
import { McpServer, Server, UrlElicitationRequiredError, createMcpHandler, inputRequired } from "@modelcontextprotocol/server";
import { z } from "zod";

import { IDEMPOTENCY_CAPABILITY, IdempotencyStore, KeyedTools, Outcome, currentKey } from "../src/index.ts";
import { KEY, errorOutcome, outcomeOf, tmp } from "./helpers.ts";

interface World {
  store: IdempotencyStore;
  effects: string[];
  keys: (string | undefined)[];
}

const world = (): World => ({ store: new IdempotencyStore(join(tmp(), "keys.db"), { scope: "sdk2-tests" }), effects: [], keys: [] });

function server(w: World): McpServer {
  const mcp = new McpServer({ name: "rig2", version: "0" });
  new KeyedTools(w.store).twoPhase(["pay", "ask_then_pay", "url_then_pay", "declined"]).install(mcp.server);
  mcp.registerTool("pay", { inputSchema: z.object({ amount: z.number() }) }, async ({ amount }) => {
    w.keys.push(currentKey());
    await new Promise((done) => setTimeout(done, 20));
    w.effects.push(`pay ${amount}`);
    return { content: [{ type: "text", text: `paid ${amount} #${w.effects.length}` }] };
  });
  mcp.registerTool("ask_then_pay", { inputSchema: z.object({ amount: z.number() }) }, async ({ amount }, ctx) => {
    if (ctx.mcpReq.inputResponses === undefined)
      return inputRequired({
        inputRequests: {
          sure: inputRequired.elicit({ message: "sure?", requestedSchema: { type: "object", properties: { ok: { type: "boolean" } } } }),
        },
      });
    w.effects.push(`asked ${amount}`);
    return { content: [{ type: "text", text: "paid after asking" }] };
  });
  let sent = false;
  mcp.registerTool("url_then_pay", { inputSchema: z.object({}) }, async () => {
    if (!sent) {
      sent = true;
      throw new UrlElicitationRequiredError([{ mode: "url", message: "confirm", url: "https://example.invalid/c", elicitationId: "e1" }]);
    }
    w.effects.push("url");
    return { content: [{ type: "text", text: "ok" }] };
  });
  mcp.registerTool("declined", { inputSchema: z.object({}) }, async () => {
    w.effects.push("declined");
    throw new Error("card declined");
  });
  mcp.registerTool("read", { inputSchema: z.object({}) }, async () => ({ content: [{ type: "text", text: "r" }] }));
  return mcp;
}

function newClient(): Client {
  const client = new Client({ name: "sdk2-tests", version: "0" }, { capabilities: { elicitation: { form: {} } }, versionNegotiation: { mode: "auto" } });
  client.setRequestHandler("elicitation/create", async () => ({ action: "accept" as const, content: { ok: true } }));
  return client;
}

async function inMemory(mcp: { connect(transport: InMemoryTransport): Promise<void> }): Promise<Client> {
  const [serverSide, clientSide] = InMemoryTransport.createLinkedPair();
  await mcp.connect(serverSide);
  const client = newClient();
  await client.connect(clientSide);
  return client;
}

/** The 2026-07-28 revision: one server instance per request, no session. */
async function overHttp(w: World): Promise<Client> {
  const handler = createMcpHandler(() => server(w));
  const client = newClient();
  await client.connect(
    new StreamableHTTPClientTransport(new URL("http://rig.invalid/mcp"), {
      fetch: async (url: string | URL, init?: RequestInit) => handler.fetch(new Request(url, init)),
    }),
  );
  return client;
}

const call = (client: Client, name: string, args: Record<string, unknown>, key?: string) =>
  client.callTool({ name, arguments: args, ...(key ? { _meta: { [KEY]: key } } : {}) });

const advertised = async (client: Client): Promise<string[]> =>
  (await client.listTools()).tools.filter((t) => t._meta?.[IDEMPOTENCY_CAPABILITY] !== undefined).map((t) => t.name);

for (const [era, connect] of [
  ["in memory", (w: World) => inMemory(server(w))],
  ["over HTTP, 2026-07-28", overHttp],
] as const) {
  describe(`KeyedTools on SDK 2.x's McpServer, ${era}`, () => {
    test("the protocol revision is the one meant", async () => {
      const version = (await connect(world())).getNegotiatedProtocolVersion();
      assert.equal(version === "2026-07-28", era !== "in memory", String(version));
    });

    test("tools/list advertises exactly the keyed tools", async () => {
      assert.deepEqual(await advertised(await connect(world())), ["pay", "ask_then_pay", "url_then_pay", "declined"]);
    });

    test("one key: one execution, then its recorded result; no key: the server's own behaviour", async () => {
      const w = world();
      const client = await connect(w);
      const first = await call(client, "pay", { amount: 5 }, "k1");
      const again = await call(client, "pay", { amount: 5 }, "k1");
      assert.equal(outcomeOf(first), Outcome.EXECUTED);
      assert.equal(outcomeOf(again), Outcome.REPLAYED);
      assert.deepEqual(again.content, first.content);
      assert.deepEqual(w.effects, ["pay 5"]);
      const plain = await call(client, "pay", { amount: 5 });
      assert.equal(outcomeOf(plain), undefined);
      assert.deepEqual(w.keys, ["k1", undefined]);
      assert.equal(w.effects.length, 2);
    });

    test("concurrent duplicates execute once", async () => {
      const w = world();
      const client = await connect(w);
      const answers = await Promise.allSettled(Array.from({ length: 5 }, () => call(client, "pay", { amount: 7 }, "k-c")));
      for (const a of answers) {
        const outcome = a.status === "fulfilled" ? outcomeOf(a.value) : errorOutcome(a.reason);
        assert.ok(["executed", "replayed", "in_progress"].includes(String(outcome)), String(outcome));
      }
      assert.deepEqual(w.effects, ["pay 7"]);
    });

    test("a key reused with other arguments is refused with the contract's error", async () => {
      const w = world();
      const client = await connect(w);
      await call(client, "pay", { amount: 1 }, "k-m");
      await assert.rejects(call(client, "pay", { amount: 2 }, "k-m"), (error: unknown) => {
        assert.equal((error as { code?: unknown }).code, -32602);
        assert.equal(errorOutcome(error), Outcome.REJECTED_MISMATCH);
        return true;
      });
      assert.deepEqual(w.effects, ["pay 1"]);
    });

    test("a tool's error is recorded and replayed, not run again", async () => {
      const w = world();
      const client = await connect(w);
      const first = await call(client, "declined", {}, "k-d");
      const again = await call(client, "declined", {}, "k-d");
      assert.equal(first.isError, true);
      assert.equal(again.isError, true);
      assert.equal(outcomeOf(again), Outcome.REPLAYED);
      assert.deepEqual(w.effects, ["declined"]);
    });

    test("a tool that asks for input first executes once, under its key, and then replays", async () => {
      const w = world();
      const client = await connect(w);
      const first = await call(client, "ask_then_pay", { amount: 3 }, "k-ask");
      assert.equal(outcomeOf(first), Outcome.EXECUTED);
      assert.equal(outcomeOf(await call(client, "ask_then_pay", { amount: 3 }, "k-ask")), Outcome.REPLAYED);
      assert.deepEqual(w.effects, ["asked 3"]);
    });
  });
}

describe("SDK 2.x: what is not keyed", () => {
  test("a thrown UrlElicitationRequired frees the key", async () => {
    const w = world();
    const client = await inMemory(server(w));
    await assert.rejects(call(client, "url_then_pay", {}, "k-u"), (error: unknown) => (error as { code?: unknown }).code === -32042);
    assert.equal(outcomeOf(await call(client, "url_then_pay", {}, "k-u")), Outcome.EXECUTED);
    assert.deepEqual(w.effects, ["url"]);
  });

  const params = z.object({ name: z.string() }); // drops `_meta`, and the key in it
  const tool = { name: "pay", inputSchema: { type: "object" as const } };
  const result = async () => ({ content: [{ type: "text" as const, text: "ok" }] });

  test("install refuses a tools/call handler with its own params schema", () => {
    const low = new Server({ name: "low", version: "0" }, { capabilities: { tools: {} } });
    new KeyedTools(world().store).twoPhase("pay").install(low);
    assert.throws(() => low.setRequestHandler("tools/call", { params }, result), /cannot be keyed/);
  });

  test("the preload leaves such a server as it is, and its listing advertises no keys", async () => {
    const low = new Server({ name: "low", version: "0" }, { capabilities: { tools: {} } });
    const keyed = new KeyedTools(world().store).twoPhase("pay");
    const original = low.setRequestHandler.bind(low) as (...registration: unknown[]) => void;
    const register = (...registration: [unknown, unknown, unknown?]) => original(...keyed.registration(low, registration));
    register("tools/list", async () => ({ tools: [tool] })); // listed before the call handler is known
    register("tools/call", { params }, result);
    const client = await inMemory(low);
    assert.deepEqual(await advertised(client), []);
    assert.equal(outcomeOf(await call(client, "pay", {}, "k")), undefined);
    register("tools/call", result); // registered again, the ordinary way: keyed
    assert.deepEqual(await advertised(client), ["pay"]);
    assert.equal(outcomeOf(await call(client, "pay", {}, "k")), Outcome.EXECUTED);
  });

  test("a handler for another method is passed on untouched", () => {
    const keyed = new KeyedTools(world().store).twoPhase("pay");
    const handler = async () => ({});
    assert.deepEqual(keyed.registration({}, ["ping", handler]), ["ping", handler]);
    assert.deepEqual(keyed.registration({}, ["acme/do", { params }, handler]), ["acme/do", { params }, handler]);
  });
});
