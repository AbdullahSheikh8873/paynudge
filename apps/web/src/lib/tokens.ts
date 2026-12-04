// Cookie names and options for the login tokens (ADR 0006, ADR 0011). No Next.js imports, so
// `node --test` can run this file.

export const ACCESS_COOKIE = "pn_access";
export const REFRESH_COOKIE = "pn_refresh";

/** A cookie is dropped this many seconds before its token expires, so a sent token is valid. */
const EXPIRY_MARGIN_SECONDS = 30;

/**
 * Seconds a cookie should live: until the JWT's `exp`, minus a margin. The signature is not
 * checked here; the API checks it on every call. Returns 0 for anything that is not a JWT.
 */
export function cookieMaxAge(jwt: string, nowSeconds = Math.floor(Date.now() / 1000)): number {
  const payload = jwt.split(".")[1];
  if (!payload) return 0;
  try {
    const claims: unknown = JSON.parse(Buffer.from(payload, "base64url").toString("utf8"));
    const exp = (claims as { exp?: unknown } | null)?.exp;
    if (typeof exp !== "number" || !Number.isFinite(exp)) return 0;
    return Math.max(0, Math.floor(exp - nowSeconds - EXPIRY_MARGIN_SECONDS));
  } catch {
    return 0;
  }
}

/**
 * Both tokens live only in these cookies:
 * - `httpOnly`: page scripts cannot read them, so an XSS bug cannot copy a token;
 * - `sameSite: "lax"`: other sites cannot make the browser send them with a form POST;
 * - `secure`: sent over HTTPS only. Local HTTP sets COOKIE_SECURE=false; anything else is secure.
 */
export function cookieOptions(maxAge: number, secure = process.env.COOKIE_SECURE !== "false") {
  return { httpOnly: true, secure, sameSite: "lax" as const, path: "/", maxAge };
}
