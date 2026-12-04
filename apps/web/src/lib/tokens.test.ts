import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { cookieMaxAge, cookieOptions } from "./tokens.ts";

function fakeJwt(claims: unknown): string {
  const part = (value: unknown) => Buffer.from(JSON.stringify(value)).toString("base64url");
  return `${part({ alg: "HS256", typ: "JWT" })}.${part(claims)}.signature`;
}

describe("cookieMaxAge", () => {
  const now = 1_800_000_000;

  it("lasts until the token expires, minus 30 seconds", () => {
    assert.equal(cookieMaxAge(fakeJwt({ exp: now + 900 }), now), 870);
    assert.equal(cookieMaxAge(fakeJwt({ exp: now + 7 * 86_400 }), now), 7 * 86_400 - 30);
  });

  it("is 0 for an expired or almost expired token", () => {
    assert.equal(cookieMaxAge(fakeJwt({ exp: now + 10 }), now), 0);
    assert.equal(cookieMaxAge(fakeJwt({ exp: now - 10 }), now), 0);
  });

  it("is 0 for anything that is not a JWT with a numeric exp", () => {
    assert.equal(cookieMaxAge("", now), 0);
    assert.equal(cookieMaxAge("not-a-token", now), 0);
    assert.equal(cookieMaxAge("a.%%%.c", now), 0);
    assert.equal(cookieMaxAge(fakeJwt({ exp: "soon" }), now), 0);
    assert.equal(cookieMaxAge(fakeJwt(null), now), 0);
  });
});

describe("cookieOptions", () => {
  it("is httpOnly, SameSite=Lax and site-wide", () => {
    assert.deepEqual(cookieOptions(60, true), {
      httpOnly: true,
      secure: true,
      sameSite: "lax",
      path: "/",
      maxAge: 60,
    });
  });

  it("is Secure unless COOKIE_SECURE is exactly 'false'", () => {
    const saved = process.env.COOKIE_SECURE;
    try {
      delete process.env.COOKIE_SECURE;
      assert.equal(cookieOptions(1).secure, true);
      process.env.COOKIE_SECURE = "0";
      assert.equal(cookieOptions(1).secure, true);
      process.env.COOKIE_SECURE = "false";
      assert.equal(cookieOptions(1).secure, false);
    } finally {
      if (saved === undefined) delete process.env.COOKIE_SECURE;
      else process.env.COOKIE_SECURE = saved;
    }
  });
});
