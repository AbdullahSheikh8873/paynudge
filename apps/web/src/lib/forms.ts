// Pure helpers for forms and redirects. No Next.js imports, so `node --test` can run them.

export type FieldErrors = Record<string, string>;

/** What a Server Action returns to its form: a message, per-field errors and the values to keep. */
export type FormState = {
  error?: string;
  fieldErrors?: FieldErrors;
  values?: Record<string, string>;
};

export const UNAVAILABLE = "PayNudge is not reachable right now. Try again in a moment.";

/** A text field, trimmed. Missing fields and file uploads give "". */
export function text(form: FormData, name: string): string {
  const value = form.get(name);
  return typeof value === "string" ? value.trim() : "";
}

/** A password field, exactly as typed: spaces at either end are part of the password. */
export function rawText(form: FormData, name: string): string {
  const value = form.get(name);
  return typeof value === "string" ? value : "";
}

/**
 * Turn FastAPI's 422 body (`{"detail": [{"loc": ["body", "email"], "msg": "..."}]}`) into one
 * message per form field. The API never echoes the rejected value, so neither does this.
 */
export function fieldErrors(body: unknown): FieldErrors {
  const errors: FieldErrors = {};
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (!Array.isArray(detail)) return errors;
  for (const issue of detail as Array<{ loc?: unknown; msg?: unknown }>) {
    if (!Array.isArray(issue?.loc) || typeof issue.msg !== "string") continue;
    const [where, field] = issue.loc;
    const key = where === "body" && typeof field === "string" ? field : "_form";
    errors[key] ??= issue.msg.replace(/^Value error, /, "");
  }
  return errors;
}

/**
 * The page to open after logging in. Only a path on this site is accepted, so a crafted link
 * such as `/login?next=//evil.example` cannot send the user to another site (open redirect).
 */
export function safeNextPath(value: unknown, fallback = "/clients"): string {
  if (typeof value !== "string" || value.length > 512) return fallback;
  if (!value.startsWith("/") || value.startsWith("//")) return fallback;
  // Browsers treat "\" like "/", and control characters can hide a scheme or host.
  if (/[\\\u0000-\u001f\u007f]/.test(value)) return fallback;
  return value;
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Ids in URLs are checked before they reach the API, so a malformed id is a plain 404. */
export function isUuid(value: unknown): value is string {
  return typeof value === "string" && UUID.test(value);
}
