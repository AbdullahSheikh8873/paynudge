// Money for the web front end (FR-04). Amounts are integer minor units, exactly as the API sends
// them; a float never holds an amount. No Next.js imports, so `node --test` runs it.
import { MINOR_UNITS } from "./currencies.ts";

/** The API's limit on one unit price, in minor units (MAX_UNIT_PRICE_CENTS in invoices.py). */
export const MAX_UNIT_PRICE_CENTS = 10 ** 12;

export function isCurrency(code: string): boolean {
  return Object.hasOwn(MINOR_UNITS, code);
}

export function currencyCodes(): string[] {
  return Object.keys(MINOR_UNITS).sort();
}

/**
 * 15630, "EUR", 2 -> "156.30 EUR"; 30000, "JPY", 0 -> "30,000 JPY". The same text as the API's
 * `format_amount`, so the page and the emails agree. Integer arithmetic only.
 */
export function formatAmount(amountCents: number, currency: string, minorUnits: number): string {
  if (!Number.isSafeInteger(amountCents)) throw new TypeError("amountCents must be an integer");
  const sign = amountCents < 0 ? "-" : "";
  const digits = BigInt(Math.abs(amountCents)).toString().padStart(minorUnits + 1, "0");
  const whole = digits.slice(0, digits.length - minorUnits);
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const text = minorUnits === 0 ? grouped : `${grouped}.${digits.slice(-minorUnits)}`;
  return `${sign}${text} ${currency}`;
}

/**
 * A typed price to integer minor units: "12.5" in EUR -> 1250, "3000" in JPY -> 3000.
 * Only digits and one dot are accepted. A comma is refused rather than guessed, because
 * "12,50" means 12.50 in much of Europe and 1250 in the UK. More decimals than the currency
 * has (12.345 EUR) are refused rather than rounded. Returns null when the text is not valid.
 */
export function parseAmount(input: string, minorUnits: number): number | null {
  const match = /^(\d{1,15})(?:\.(\d+))?$/.exec(input.trim());
  if (!match) return null;
  const [, whole, fraction = ""] = match;
  if (fraction.length > minorUnits) return null;
  const scale = 10n ** BigInt(minorUnits);
  const cents = BigInt(whole) * scale + BigInt(fraction.padEnd(minorUnits, "0") || "0");
  if (cents > BigInt(MAX_UNIT_PRICE_CENTS)) return null;
  return Number(cents);
}

/**
 * A quantity as the API wants it: a decimal string with at most 3 decimals, above 0 and at most
 * 1,000,000 ("1.5", never the float 1.5). Returns the trimmed text, or null.
 */
export function parseQuantity(input: string): string | null {
  const text = input.trim();
  const match = /^(\d{1,7})(?:\.(\d{1,3}))?$/.exec(text);
  if (!match) return null;
  const [, whole, fraction = ""] = match;
  const thousandths = Number(whole) * 1000 + Number(fraction.padEnd(3, "0"));
  if (thousandths <= 0 || thousandths > 1_000_000_000) return null;
  return text;
}
