// The only place that calls the PayNudge API. Runs on the Next.js server, never in the browser:
// API_URL is not a NEXT_PUBLIC_ variable, so it is never sent to the browser either.
// No Next.js imports, so it is used by proxy.ts and Server Actions alike and `node --test` runs it.
import { randomUUID } from "node:crypto";

import { log } from "./log.ts";

export type Method = "GET" | "POST" | "PATCH" | "DELETE";

/** `status` 0 means the API could not be reached (refused, timed out, bad response). */
export type ApiResult<T> =
  | { ok: true; status: number; data: T }
  | { ok: false; status: number; data: unknown };

export type CallOptions = {
  /** Values for `{name}` placeholders in the route, URL-encoded. */
  params?: Record<string, string>;
  query?: Record<string, string>;
  body?: unknown;
  /** The access token; sent as `Authorization: Bearer ...`. */
  token?: string;
  /**
   * The browser's address (`browserAddress`), sent as `X-Forwarded-For`. Only login and
   * registration pass it: they are the calls the API rate-limits per address (ADR 0013).
   * It is never logged.
   */
  clientIp?: string;
  timeoutMs?: number;
};

function apiBaseUrl(): string {
  const url = process.env.API_URL;
  if (!url) throw new Error("API_URL is not set");
  return url.replace(/\/+$/, "");
}

/**
 * Call the API. `route` is a template such as `/v1/clients/{id}`: the log line shows the
 * template, never the filled-in path, so ids and public invoice tokens stay out of logs.
 */
export async function callApi<T = unknown>(
  method: Method,
  route: string,
  options: CallOptions = {},
): Promise<ApiResult<T>> {
  const path = route.replace(/\{(\w+)\}/g, (_, name: string) => {
    const value = options.params?.[name];
    if (value === undefined) throw new Error(`missing route parameter ${name}`);
    return encodeURIComponent(value);
  });
  const url = new URL(apiBaseUrl() + path);
  for (const [key, value] of Object.entries(options.query ?? {})) url.searchParams.set(key, value);

  // The same id appears in this log line and in the API's log line for the call.
  const requestId = randomUUID().replaceAll("-", "");
  const headers: Record<string, string> = { Accept: "application/json", "X-Request-ID": requestId };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (options.token) headers.Authorization = `Bearer ${options.token}`;
  if (options.clientIp) headers["X-Forwarded-For"] = options.clientIp;

  const started = performance.now();
  let status = 0;
  try {
    const response = await fetch(url, {
      method,
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(options.timeoutMs ?? 10_000),
    });
    status = response.status;
    const raw = await response.text();
    const data: unknown = raw ? JSON.parse(raw) : null;
    return response.ok ? { ok: true, status, data: data as T } : { ok: false, status, data };
  } catch (error) {
    status = 0;
    log("ERROR", "api unreachable", {
      request_id: requestId,
      method,
      route,
      error: error instanceof Error ? error.name : "unknown",
    });
    return { ok: false, status: 0, data: null };
  } finally {
    log(status >= 500 || status === 0 ? "ERROR" : "INFO", "api call", {
      request_id: requestId,
      method,
      route,
      status,
      duration_ms: Math.round((performance.now() - started) * 10) / 10,
    });
  }
}
