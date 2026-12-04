// Reads the invoice form into the body of `POST /v1/invoices` (US-03). Pure, so `node --test`
// runs it. The API checks everything again; checking here first keeps the typed values on the
// page and puts each message next to its field. Error keys follow the API's paths
// (`line_items.0.unit_price_cents`), so an error from either side lands in the same place.
import { MINOR_UNITS } from "./currencies.ts";
import { isIsoDate } from "./dates.ts";
import { isUuid, text, type FieldErrors } from "./forms.ts";
import { isCurrency, parseAmount, parseQuantity } from "./money.ts";

/** The API accepts at most this many line items (MAX_LINE_ITEMS in invoices.py). */
export const MAX_LINES = 100;
const MAX_DESCRIPTION = 500;

export type InvoiceValues = {
  client_id: string;
  currency: string;
  issue_date: string;
  due_date: string;
};

/** One line as typed: the price is text such as "12.50", not yet minor units. */
export type LineValues = { description: string; quantity: string; unit_price: string };

export type InvoiceBody = InvoiceValues & {
  line_items: Array<{ description: string; quantity: string; unit_price_cents: number }>;
};

export type ParsedInvoice =
  | { ok: true; body: InvoiceBody; values: InvoiceValues; lines: LineValues[] }
  | { ok: false; errors: FieldErrors; values: InvoiceValues; lines: LineValues[] };

function strings(form: FormData, name: string): string[] {
  return form.getAll(name).map((value) => (typeof value === "string" ? value.trim() : ""));
}

/** The typed values, with completely empty line rows left out. */
export function readInvoiceForm(form: FormData): { values: InvoiceValues; lines: LineValues[] } {
  const values = {
    client_id: text(form, "client_id"),
    currency: text(form, "currency").toUpperCase(),
    issue_date: text(form, "issue_date"),
    due_date: text(form, "due_date"),
  };
  const descriptions = strings(form, "description");
  const quantities = strings(form, "quantity");
  const prices = strings(form, "unit_price");
  const rows = Math.max(descriptions.length, quantities.length, prices.length);
  const lines: LineValues[] = [];
  for (let i = 0; i < rows; i++) {
    const line = {
      description: descriptions[i] ?? "",
      quantity: quantities[i] ?? "",
      unit_price: prices[i] ?? "",
    };
    if (line.description || line.quantity || line.unit_price) lines.push(line);
  }
  return { values, lines };
}

export function parseInvoiceForm(form: FormData): ParsedInvoice {
  const { values, lines } = readInvoiceForm(form);
  const errors: FieldErrors = {};

  if (!isUuid(values.client_id)) errors.client_id = "Choose a client.";
  // isCurrency first: a plain lookup would find "toString" on every object.
  const minorUnits = isCurrency(values.currency) ? MINOR_UNITS[values.currency] : undefined;
  if (minorUnits === undefined) errors.currency = "Choose a currency.";
  if (!isIsoDate(values.issue_date)) errors.issue_date = "Enter the issue date.";
  if (!isIsoDate(values.due_date)) errors.due_date = "Enter the due date.";
  else if (!errors.issue_date && values.due_date < values.issue_date) {
    errors.due_date = "The due date cannot be before the issue date.";
  }

  if (lines.length === 0) errors.line_items = "Add at least one line.";
  if (lines.length > MAX_LINES) errors.line_items = `An invoice can have at most ${MAX_LINES} lines.`;

  const lineItems: InvoiceBody["line_items"] = [];
  lines.forEach((line, i) => {
    const at = `line_items.${i}`;
    if (!line.description) errors[`${at}.description`] = "Enter a description.";
    else if (line.description.length > MAX_DESCRIPTION) {
      errors[`${at}.description`] = `At most ${MAX_DESCRIPTION} characters.`;
    }
    const quantity = parseQuantity(line.quantity);
    if (quantity === null) {
      errors[`${at}.quantity`] = "A number above 0 with at most 3 decimals, such as 1.5.";
    }
    const cents = minorUnits === undefined ? null : parseAmount(line.unit_price, minorUnits);
    if (minorUnits !== undefined && cents === null) {
      errors[`${at}.unit_price_cents`] =
        minorUnits === 0
          ? `A whole number in ${values.currency}, such as 1200.`
          : `An amount with a dot and at most ${minorUnits} decimals, such as 12.50.`;
    }
    if (quantity !== null && cents !== null) {
      lineItems.push({ description: line.description, quantity, unit_price_cents: cents });
    }
  });

  if (Object.keys(errors).length > 0) return { ok: false, errors, values, lines };
  return { ok: true, body: { ...values, line_items: lineItems }, values, lines };
}
