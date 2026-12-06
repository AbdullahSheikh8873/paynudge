// The browser's address, passed to the API so its login and registration limits count each
// browser on its own instead of every browser as the web container (SEC-13, ADR 0013).
// No Next.js imports, so `node --test` runs it.
import { isIP } from "node:net";

/** Name of the header the address arrives in and is passed on in. */
export const FORWARDED_FOR = "x-forwarded-for";

/**
 * The last entry of `X-Forwarded-For`, if it is an IP address; otherwise undefined.
 *
 * Next.js puts the connection's address in this header only when the request has none, so the
 * value is trustworthy only when a proxy in front replaces whatever the browser sent. Caddy does
 * that in production (Phase 4); locally only this machine can reach the web server. The last
 * entry is the one the nearest proxy wrote. Anything that is not a plain address (a name, a
 * port, garbage) is dropped, and the API then counts the web container's address instead.
 */
export function browserAddress(forwardedFor: string | null | undefined): string | undefined {
  if (!forwardedFor || forwardedFor.length > 1024) return undefined;
  const last = forwardedFor.split(",").at(-1)?.trim() ?? "";
  return isIP(last) ? last : undefined;
}
