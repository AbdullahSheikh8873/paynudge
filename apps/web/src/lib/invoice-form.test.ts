import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { MAX_LINES, parseInvoiceForm } from "./invoice-form.ts";

const CLIENT = "0f8fad5b-d9cb-469f-a165-70867728950e";

function form(fields: Record<string, string>, lines: Array<[string, string, string]>): FormData {
  const data = new FormData();
  for (const [name, value] of Object.entries(fields)) data.set(name, value);
  for (const [description, quantity, price] of lines) {
    data.append("description", description);
    data.append("quantity", quantity);
    data.append("unit_price", price);
  }
  return data;
}

const header = { client_id: CLIENT, currency: "eur", issue_date: "2026-12-05", due_date: "2026-12-19" };

describe("parseInvoiceForm", () => {
  it("builds the API body with integer minor units and quantities as strings", () => {
    const parsed = parseInvoiceForm(
      form(header, [
        ["Design work", "1.5", "100"],
        ["", "", ""], // an empty row is ignored
        ["Hosting", "1", "6.30"],
      ]),
    );
    assert.equal(parsed.ok, true);
    assert.deepEqual(parsed.ok && parsed.body, {
      client_id: CLIENT,
      currency: "EUR",
      issue_date: "2026-12-05",
      due_date: "2026-12-19",
      line_items: [
        { description: "Design work", quantity: "1.5", unit_price_cents: 10000 },
        { description: "Hosting", quantity: "1", unit_price_cents: 630 },
      ],
    });
  });

  it("uses the currency's minor units (JPY has none, KWD has 3)", () => {
    const yen = parseInvoiceForm(form({ ...header, currency: "JPY" }, [["Work", "1", "3000"]]));
    assert.equal(yen.ok && yen.body.line_items[0].unit_price_cents, 3000);
    const dinar = parseInvoiceForm(form({ ...header, currency: "KWD" }, [["Work", "1", "1.5"]]));
    assert.equal(dinar.ok && dinar.body.line_items[0].unit_price_cents, 1500);
    const badYen = parseInvoiceForm(form({ ...header, currency: "JPY" }, [["Work", "1", "12.50"]]));
    assert.equal(badYen.ok, false);
    assert.match(!badYen.ok ? badYen.errors["line_items.0.unit_price_cents"] : "", /whole number/);
  });

  it("puts each problem under the API's path for that field and keeps the typed values", () => {
    const parsed = parseInvoiceForm(
      form({ ...header, client_id: "x", currency: "toString", due_date: "2026-12-01" }, [
        ["", "0", "12,50"],
      ]),
    );
    assert.equal(parsed.ok, false);
    if (parsed.ok) return;
    assert.deepEqual(Object.keys(parsed.errors).sort(), [
      "client_id",
      "currency",
      "due_date",
      "line_items.0.description",
      "line_items.0.quantity",
    ]);
    assert.deepEqual(parsed.lines, [{ description: "", quantity: "0", unit_price: "12,50" }]);
  });

  it("refuses a due date before the issue date, and impossible dates", () => {
    const early = parseInvoiceForm(form({ ...header, due_date: "2026-12-04" }, [["W", "1", "1"]]));
    assert.match(!early.ok ? early.errors.due_date : "", /before the issue date/);
    const bad = parseInvoiceForm(form({ ...header, issue_date: "2026-02-30" }, [["W", "1", "1"]]));
    assert.equal(!bad.ok && bad.errors.issue_date, "Enter the issue date.");
  });

  it("needs between 1 and 100 lines", () => {
    const none = parseInvoiceForm(form(header, [["", "", ""]]));
    assert.equal(!none.ok && none.errors.line_items, "Add at least one line.");
    const many = Array.from({ length: MAX_LINES + 1 }, () => ["W", "1", "1"] as [string, string, string]);
    assert.match(!parseInvoiceForm(form(header, many)).ok ? "refused" : "", /refused/);
  });
});
