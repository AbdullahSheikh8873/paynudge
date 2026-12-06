// The web's copy of the currency table must match the API's, or a typed price would be sent
// with the wrong number of decimals (12.50 JPY read as 1250 yen). The check image gets the
// API's file through a named build context (apps/web/Dockerfile, stage `check`).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";

import { ISO_4217_PUBLISHED, MINOR_UNITS } from "./currencies.ts";

const apiFile =
  process.env.API_CURRENCIES_PY ??
  new URL("../../../api/src/paynudge/currencies.py", import.meta.url).pathname;

describe("currencies.ts matches apps/api/src/paynudge/currencies.py", () => {
  const source = readFileSync(apiFile, "utf8");

  it("has the same codes and minor units", () => {
    const api = Object.fromEntries(
      [...source.matchAll(/^\s+"([A-Z]{3})": (\d),$/gm)].map(([, code, digits]) => [
        code,
        Number(digits),
      ]),
    );
    assert.ok(Object.keys(api).length > 150, "the API's table was not parsed");
    assert.deepEqual({ ...MINOR_UNITS }, api);
  });

  it("is copied from the same ISO 4217 publication", () => {
    assert.match(source, new RegExp(`ISO_4217_PUBLISHED = "${ISO_4217_PUBLISHED}"`));
  });
});
