// Against a running service: BASE=http://127.0.0.1:8798 node --test test/service.test.mjs
// Start that one with: npx wrangler dev --port 8798 --var MINUTES:0.1
import assert from "node:assert/strict";
import { test } from "node:test";

const BASE = process.env.BASE;
const open = async () => (await (await fetch(`${BASE}/new`, { method: "POST" })).json()).room;
const send = (room, body) =>
  fetch(`${BASE}/r/${room}/mcp`, { method: "POST", body: typeof body === "string" ? body : JSON.stringify(body) });
const ask = (method, params) => ({ jsonrpc: "2.0", id: 1, method, params });

test("what is not a request gets an error and no crash", async () => {
  const room = await open();
  for (const [body, status] of [["{", 400], ["null", 400], ["[]", 400], ["7", 400], ['{"id":1}', 400], ["x".repeat(70_000), 413]]) {
    assert.equal((await send(room, body)).status, status, body.slice(0, 9));
  }
  for (const params of [undefined, null, {}, { name: 5 }, { name: "next_job", arguments: [] }, { name: "next_job", arguments: 5 }]) {
    const answer = await (await send(room, ask("tools/call", params))).json();
    assert.equal(answer.error.code, -32602);
  }
  for (const given of [{ to: {}, subject: "", body: "" }, { to: null, subject: "", body: "" }]) {
    const answer = await (await send(room, ask("tools/call", { name: "send_email", arguments: given }))).json();
    assert.equal(answer.result.isError, true);
  }
  assert.equal((await send(room, { jsonrpc: "2.0", method: "notifications/initialized" })).status, 202);
});

test("a room has to be opened first, and has an end to its calls", async () => {
  assert.equal((await send("0".repeat(32), ask("tools/list"))).status, 404);
  const room = await open();
  let last;
  for (let n = 0; n < 401; n += 1) last = await (await send(room, ask("tools/call", { name: "next_job" }))).json();
  assert.equal(last.error.code, -32002);
});

test("the page hears of each change, and a room is deleted", { timeout: 20_000 }, async () => {
  const room = await open();
  const heard = [];
  const socket = new WebSocket(`${BASE.replace("http", "ws")}/r/${room}/live`);
  const closed = new Promise((done) => (socket.onclose = done));
  socket.onmessage = ({ data }) => heard.push(JSON.parse(data));
  await new Promise((done) => (socket.onopen = done));
  await send(room, ask("tools/list"));
  await send(room, ask("tools/call", { name: "refund_order", arguments: { order_id: "A-1017", amount: 25 } }));
  await closed;
  assert.deepEqual(heard.map((state) => [state.reached, state.jobs[0].right]), [[false, 0], [true, 0], [true, 1]]);
  assert.equal((await fetch(`${BASE}/r/${room}/see`)).status, 404);
  assert.equal((await send(room, ask("tools/list"))).status, 404);
});
