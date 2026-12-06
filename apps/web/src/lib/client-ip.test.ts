import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { browserAddress } from "./client-ip.ts";

// Documentation addresses (RFC 5737, RFC 3849), never real ones.
describe("browserAddress", () => {
  it("returns the address the nearest proxy wrote", () => {
    assert.equal(browserAddress("203.0.113.1"), "203.0.113.1");
    assert.equal(browserAddress("198.51.100.7, 203.0.113.1"), "203.0.113.1");
    assert.equal(browserAddress("198.51.100.7,203.0.113.1 "), "203.0.113.1");
  });

  it("accepts IPv6, including the IPv4-mapped form Node.js reports", () => {
    assert.equal(browserAddress("2001:db8::1"), "2001:db8::1");
    assert.equal(browserAddress("::ffff:203.0.113.1"), "::ffff:203.0.113.1");
  });

  it("drops anything that is not a plain address", () => {
    for (const value of [
      null,
      undefined,
      "",
      " ",
      "203.0.113.1,",
      "unknown",
      "evil.example.com",
      "203.0.113.1:4321",
      "[2001:db8::1]",
      "203.0.113.300",
      "203.0.113.1\r\nX-Other: 1",
      `${"192.0.2.1, ".repeat(200)}203.0.113.1`, // longer than any real chain of proxies
    ]) {
      assert.equal(browserAddress(value), undefined, String(value));
    }
  });
});
