import assert from "node:assert/strict";
import { createServer, type IncomingMessage, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { after, before, beforeEach, describe, it, mock } from "node:test";

import { callApi } from "./api-client.ts";

type Seen = { method?: string; url?: string; headers: IncomingMessage["headers"]; body: string };

let server: Server;
let seen: Seen;
let reply: { status: number; body: string };
let lines: string[];

before(async () => {
  server = createServer((request, response) => {
    let body = "";
    request.on("data", (chunk) => (body += chunk));
    request.on("end", () => {
      seen = { method: request.method, url: request.url, headers: request.headers, body };
      response.writeHead(reply.status, { "Content-Type": "application/json" });
      response.end(reply.body);
    });
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  process.env.API_URL = `http://127.0.0.1:${(server.address() as AddressInfo).port}/`;
});

after(() => server.close());

beforeEach(() => {
  reply = { status: 200, body: "[]" };
  lines = [];
  mock.method(console, "log", (line: string) => lines.push(line));
  mock.method(console, "error", (line: string) => lines.push(line));
});

describe("callApi", () => {
  it("sends the token, a request id and a JSON body, and parses the answer", async () => {
    reply = { status: 201, body: '{"id":"c1"}' };
    const result = await callApi("POST", "/v1/clients", { body: { name: "Ada" }, token: "tok" });

    assert.deepEqual(result, { ok: true, status: 201, data: { id: "c1" } });
    assert.equal(seen.method, "POST");
    assert.equal(seen.url, "/v1/clients");
    assert.equal(seen.headers.authorization, "Bearer tok");
    assert.equal(seen.headers["content-type"], "application/json");
    assert.match(String(seen.headers["x-request-id"]), /^[0-9a-f]{32}$/);
    assert.equal(seen.body, '{"name":"Ada"}');
  });

  it("sends the browser's address only when given, and never logs it", async () => {
    await callApi("POST", "/v1/auth/login", { body: {}, clientIp: "203.0.113.1" });
    assert.equal(seen.headers["x-forwarded-for"], "203.0.113.1");
    assert.ok(!lines.join("\n").includes("203.0.113.1"));

    await callApi("POST", "/v1/auth/login", { body: {} });
    assert.equal(seen.headers["x-forwarded-for"], undefined);
  });

  it("encodes route parameters and adds the query", async () => {
    await callApi("GET", "/v1/clients/{id}", { params: { id: "a/../b c" }, query: { x: "1" } });
    assert.equal(seen.url, "/v1/clients/a%2F..%2Fb%20c?x=1");
  });

  it("logs the route template, never the filled-in path or the token", async () => {
    await callApi("GET", "/v1/clients/{id}", { params: { id: "secret-id" }, token: "tok-123" });
    const entry = JSON.parse(lines.at(-1)!);
    assert.equal(entry.message, "api call");
    assert.equal(entry.route, "/v1/clients/{id}");
    assert.equal(entry.status, 200);
    assert.equal(entry.request_id, seen.headers["x-request-id"]);
    assert.ok(!lines.join("\n").includes("secret-id"));
    assert.ok(!lines.join("\n").includes("tok-123"));
  });

  it("returns an error status with the body", async () => {
    reply = { status: 422, body: '{"detail":[]}' };
    const result = await callApi("POST", "/v1/clients", { body: {} });
    assert.deepEqual(result, { ok: false, status: 422, data: { detail: [] } });
  });

  it("returns status 0 when the API cannot be reached", async () => {
    const saved = process.env.API_URL;
    process.env.API_URL = "http://127.0.0.1:9"; // nothing listens on the discard port
    try {
      const result = await callApi("GET", "/v1/clients", { timeoutMs: 2000 });
      assert.deepEqual(result, { ok: false, status: 0, data: null });
      assert.ok(lines.some((line) => JSON.parse(line).message === "api unreachable"));
    } finally {
      process.env.API_URL = saved;
    }
  });

  it("refuses a route with a missing parameter", async () => {
    await assert.rejects(callApi("GET", "/v1/clients/{id}"), /missing route parameter id/);
  });
});
