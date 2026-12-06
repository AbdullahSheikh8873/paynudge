import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { formatAmount, isCurrency, MAX_UNIT_PRICE_CENTS, parseAmount, parseQuantity } from "./money.ts";

describe("formatAmount (the same text as the API's format_amount)", () => {
  it("formats 2, 0 and 3 decimal currencies", () => {
    assert.equal(formatAmount(15630, "EUR", 2), "156.30 EUR");
    assert.equal(formatAmount(30000, "JPY", 0), "30,000 JPY");
    assert.equal(formatAmount(1234567, "KWD", 3), "1,234.567 KWD");
  });

  it("pads small amounts and keeps the sign", () => {
    assert.equal(formatAmount(5, "EUR", 2), "0.05 EUR");
    assert.equal(formatAmount(0, "EUR", 2), "0.00 EUR");
    assert.equal(formatAmount(-123456789, "USD", 2), "-1,234,567.89 USD");
  });

  it("refuses a float", () => {
    assert.throws(() => formatAmount(1.5, "EUR", 2), TypeError);
  });
});

describe("parseAmount (typed price to integer minor units)", () => {
  it("converts by the currency's minor units", () => {
    assert.equal(parseAmount("12.5", 2), 1250);
    assert.equal(parseAmount("12.50", 2), 1250);
    assert.equal(parseAmount(" 1250 ", 2), 125000);
    assert.equal(parseAmount("3000", 0), 3000);
    assert.equal(parseAmount("1.234", 3), 1234);
    assert.equal(parseAmount("0", 2), 0);
  });

  it("is exact where floating point is not", () => {
    // 0.1 + 0.2 style errors: 19.99 * 100 is 1998.9999999999998 as a float.
    assert.equal(parseAmount("19.99", 2), 1999);
    assert.equal(parseAmount("1.15", 2), 115);
  });

  for (const [input, digits] of [
    ["12,50", 2], // a decimal comma is refused, never guessed
    ["1,250.00", 2],
    ["12.345", 2], // more decimals than the currency has
    ["12.5", 0],
    ["-1", 2],
    ["1e3", 2],
    ["", 2],
    [".5", 2],
    ["12.", 2],
    ["٣", 2], // non-ASCII digits
  ] as const) {
    it(`refuses ${JSON.stringify(input)} with ${digits} decimals`, () => {
      assert.equal(parseAmount(input, digits), null);
    });
  }

  it("refuses more than the API's maximum unit price", () => {
    assert.equal(parseAmount("10000000000", 2), MAX_UNIT_PRICE_CENTS);
    assert.equal(parseAmount("10000000000.01", 2), null);
  });
});

describe("parseQuantity (a decimal string for the API)", () => {
  it("keeps valid quantities as text", () => {
    assert.equal(parseQuantity("1"), "1");
    assert.equal(parseQuantity(" 1.5 "), "1.5");
    assert.equal(parseQuantity("0.001"), "0.001");
    assert.equal(parseQuantity("1000000"), "1000000");
  });

  for (const bad of ["0", "0.000", "-1", "1.2345", "1000000.001", "1,5", "abc", ""]) {
    it(`refuses ${JSON.stringify(bad)}`, () => {
      assert.equal(parseQuantity(bad), null);
    });
  }
});

describe("isCurrency", () => {
  it("knows circulating ISO 4217 codes only", () => {
    assert.equal(isCurrency("EUR"), true);
    assert.equal(isCurrency("eur"), false);
    assert.equal(isCurrency("XAU"), false); // gold is not a currency to invoice in
    assert.equal(isCurrency("toString"), false);
  });
});
