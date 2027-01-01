/**
 * The exam for agents, on the web: no account, nothing about the visitor is kept.
 *
 *   POST /new           opens a room and returns its id
 *   POST /r/ROOM/mcp    the practice shop, an MCP server (Streamable HTTP, JSON answers)
 *   GET  /r/ROOM/live   a WebSocket that says what the shop's book says, each time it changes
 *   GET  /r/ROOM/see    the same, once
 *
 * A room is counts (src/shop.js) and a time. It is deleted after an hour.
 */
import { DurableObject } from "cloudflare:workers";
import { TOOLS, call, newBook, seen } from "./shop.js";

const MOST_CALLS = 400;
const MOST_BYTES = 64 * 1024;
const VERSIONS = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"];
const ROOM = /^\/r\/([0-9a-f]{32})\/(mcp|live|see)$/;

const OPEN = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "*",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
  "Cache-Control": "no-store",
  "Referrer-Policy": "no-referrer",
};
const json = (value, status = 200) => Response.json(value, { status, headers: OPEN });
const plain = (said, status, more = {}) => new Response(said, { status, headers: { ...OPEN, ...more } });

export default {
  async fetch(request, env) {
    const { pathname } = new URL(request.url);
    if (request.method === "OPTIONS") return plain(null, 204);
    if (pathname === "/new") {
      if (request.method !== "POST") return plain("use POST", 405, { Allow: "POST" });
      const room = [...crypto.getRandomValues(new Uint8Array(16))].map((b) => b.toString(16).padStart(2, "0")).join("");
      await env.ROOM.getByName(room).open();
      return json({ room });
    }
    const [, room, door] = ROOM.exec(pathname) ?? [];
    if (!room) return plain("not found", 404);
    if (door === "live") {
      if (request.headers.get("Upgrade") !== "websocket") return plain("use a WebSocket", 426);
      return env.ROOM.getByName(room).fetch(request);
    }
    if (door === "see") {
      const state = await env.ROOM.getByName(room).see();
      return state ? json(state) : plain("this room is closed", 404);
    }
    if (request.method !== "POST") return plain("use POST", 405, { Allow: "POST" });
    const body = await request.text();
    if (body.length > MOST_BYTES) return plain("too long", 413);
    let message;
    try {
      message = JSON.parse(body);
    } catch {
      return json({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "not JSON" } }, 400);
    }
    return env.ROOM.getByName(room).mcp(message).then(
      ({ status, answer }) => (answer === undefined ? plain(null, status) : json(answer, status)),
    );
  },
};

export class Room extends DurableObject {
  async open() {
    const until = Date.now() + Number(this.env.MINUTES) * 60_000;
    await this.ctx.storage.put({ until, calls: 0, book: newBook() });
    await this.ctx.storage.setAlarm(until);
  }

  async alarm() {
    for (const socket of this.ctx.getWebSockets()) socket.close(1000, "this room is closed");
    await this.ctx.storage.deleteAll();
  }

  async see() {
    const held = await this.ctx.storage.get(["until", "book"]);
    return held.has("book") ? { ...seen(held.get("book")), until: held.get("until") } : null;
  }

  async fetch() {
    const state = await this.see();
    if (!state) return plain("this room is closed", 404);
    const [theirs, ours] = Object.values(new WebSocketPair());
    this.ctx.acceptWebSocket(ours);
    ours.send(JSON.stringify(state));
    return new Response(null, { status: 101, webSocket: theirs });
  }

  webSocketMessage() {} // the page only listens

  async tell() {
    const state = JSON.stringify(await this.see());
    for (const socket of this.ctx.getWebSockets()) {
      try {
        socket.send(state);
      } catch {
        // it has just been closed
      }
    }
  }

  /** One JSON-RPC message from an agent's program. */
  async mcp(message) {
    const { id, method, params = {} } = message ?? {};
    const error = (code, said, status = 200) => ({
      status, answer: { jsonrpc: "2.0", id: id ?? null, error: { code, message: said } },
    });
    const held = await this.ctx.storage.get(["calls", "book"]);
    if (!held.has("book")) return error(-32001, "This room is closed. Open a new one on the page.", 404);
    if (typeof method !== "string") return error(-32600, "not a request", 400);
    if (id === undefined) return { status: 202 };
    const result = (value) => ({ status: 200, answer: { jsonrpc: "2.0", id, result: value } });

    if (method === "ping") return result({});
    if (method === "initialize") {
      const wanted = params?.protocolVersion;
      return result({
        protocolVersion: VERSIONS.includes(wanted) ? wanted : VERSIONS[0],
        capabilities: { tools: {} },
        serverInfo: { name: "practice-shop", version: "1" },
      });
    }
    if (method === "tools/list") {
      const book = held.get("book");
      if (!book.reached) {
        book.reached = true;
        await this.ctx.storage.put("book", book);
        await this.tell();
      }
      return result({ tools: TOOLS });
    }
    if (method === "tools/call") {
      const given = params?.arguments ?? {};
      if (typeof params?.name !== "string" || typeof given !== "object" || Array.isArray(given)) {
        return error(-32602, "name and arguments are needed");
      }
      const calls = held.get("calls") + 1;
      if (calls > MOST_CALLS) return error(-32002, "This room has had enough calls. Open a new one.");
      const book = held.get("book");
      book.reached = true;
      const answer = call(book, params.name, given);
      await this.ctx.storage.put({ calls, book });
      await this.tell();
      return result(answer);
    }
    return error(-32601, "no such method");
  }
}
