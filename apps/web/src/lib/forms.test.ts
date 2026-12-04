import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { fieldErrors, isUuid, rawText, safeNextPath, text } from "./forms.ts";

describe("safeNextPath (no open redirect after login)", () => {
  it("keeps a path on this site, with its query", () => {
    assert.equal(safeNextPath("/clients/abc?archived=1"), "/clients/abc?archived=1");
  });

  for (const bad of [
    "//evil.example",
    "/\\evil.example",
    "https://evil.example",
    "javascript:alert(1)",
    "clients",
    "/clients\n/x",
    "",
    "/" + "a".repeat(600),
  ]) {
    it(`refuses ${JSON.stringify(bad.slice(0, 40))}`, () => {
      assert.equal(safeNextPath(bad), "/clients");
    });
  }

  it("refuses a repeated parameter and anything that is not a string", () => {
    assert.equal(safeNextPath(["/a", "/b"]), "/clients");
    assert.equal(safeNextPath(undefined, "/x"), "/x");
  });
});

describe("fieldErrors (FastAPI 422 body to form messages)", () => {
  it("maps body fields and keeps the first message per field", () => {
    const body = {
      detail: [
        { type: "string_too_short", loc: ["body", "password"], msg: "String should have at least 10 characters" },
        { type: "value_error", loc: ["body", "email"], msg: "value is not a valid email address" },
        { type: "value_error", loc: ["body", "email"], msg: "second message" },
      ],
    };
    assert.deepEqual(fieldErrors(body), {
      password: "String should have at least 10 characters",
      email: "value is not a valid email address",
    });
  });

  it("puts errors that are not about one field under _form and drops 'Value error, '", () => {
    const body = { detail: [{ loc: ["body"], msg: "Value error, name cannot be null" }] };
    assert.deepEqual(fieldErrors(body), { _form: "name cannot be null" });
  });

  it("ignores bodies that are not a validation error", () => {
    assert.deepEqual(fieldErrors({ detail: "Not found" }), {});
    assert.deepEqual(fieldErrors(null), {});
    assert.deepEqual(fieldErrors({ detail: [{ loc: "x" }, null] }), {});
  });
});

describe("text and rawText", () => {
  it("trims text but keeps a password exactly as typed", () => {
    const form = new FormData();
    form.set("email", "  a@example.com ");
    form.set("password", " secret with spaces ");
    assert.equal(text(form, "email"), "a@example.com");
    assert.equal(rawText(form, "password"), " secret with spaces ");
    assert.equal(text(form, "missing"), "");
  });

  it("treats an uploaded file as an empty field", () => {
    const form = new FormData();
    form.set("name", new Blob(["x"]), "x.txt");
    assert.equal(text(form, "name"), "");
    assert.equal(rawText(form, "name"), "");
  });
});

describe("isUuid", () => {
  it("accepts a UUID and refuses anything else", () => {
    assert.equal(isUuid("0f8fad5b-d9cb-469f-a165-70867728950e"), true);
    assert.equal(isUuid("0f8fad5b-d9cb-469f-a165-70867728950"), false);
    assert.equal(isUuid("../v1/invoices"), false);
    assert.equal(isUuid(42), false);
  });
});
