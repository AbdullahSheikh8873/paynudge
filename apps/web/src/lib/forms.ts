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
 * message per form field. A nested field is keyed by its path: `["body", "line_items", 0,
 * "quantity"]` becomes `line_items.0.quantity`. A plain-text detail (the API's own 422, such as
 * "due_date cannot be before issue_date") goes under `_form`. The API never echoes the rejected
 * value, so neither does this.
 */
export function fieldErrors(body: unknown): FieldErrors {
  const errors: FieldErrors = {};
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return { _form: detail };
  if (!Array.isArray(detail)) return errors;
  for (const issue of detail as Array<{ loc?: unknown; msg?: unknown }>) {
    if (!Array.isArray(issue?.loc) || typeof issue.msg !== "string") continue;
    const [where, ...path] = issue.loc as unknown[];
    const named = path.length > 0 && typeof path[0] === "string";
    const key = where === "body" && named ? path.map(String).join(".") : "_form";
    errors[key] ??= issue.msg.replace(/^Value error, /, "");
  }
  return errors;
}

/** The detail text of an API error, if it is a plain string (our API's own 409 and 502). */
export function apiMessage(body: unknown): string | undefined {
  const detail = (body as { detail?: unknown } | null)?.detail;
  return typeof detail === "string" ? detail : undefined;
}

/**
 * The page to open after logging in. Only a path on this site is accepted, so a crafted link
 * such as `/login?next=//evil.example` cannot send the user to another site (open redirect).
 */
export function safeNextPath(value: unknown, fallback = "/"): string {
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

// The API makes 43-character tokens (`secrets.token_urlsafe(32)`) and refuses anything over 128.
const PUBLIC_TOKEN = /^[A-Za-z0-9_-]{16,128}$/;

/** A public invoice token is URL-safe base64; anything else is a 404 without an API call. */
export function isPublicToken(value: unknown): value is string {
  return typeof value === "string" && PUBLIC_TOKEN.test(value);
}
