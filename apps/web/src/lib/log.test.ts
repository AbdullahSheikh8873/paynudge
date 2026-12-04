import assert from "node:assert/strict";
import { it } from "node:test";

import { formatLog } from "./log.ts";

it("writes one JSON line with the same fields as the API's logs", () => {
  const line = formatLog("INFO", "api call", { request_id: "abc" }, new Date("2026-12-04T10:00:00Z"));
  assert.ok(!line.includes("\n"));
  assert.deepEqual(JSON.parse(line), {
    timestamp: "2026-12-04T10:00:00.000Z",
    level: "INFO",
    service: process.env.SERVICE_NAME ?? "web",
    message: "api call",
    request_id: "abc",
  });
});
