// API calls for Server Components and Server Actions: they read the access token from the
// httpOnly cookie. The API checks the token and scopes every query to its user (FR-02).
import { cookies } from "next/headers";
import { notFound, redirect } from "next/navigation";

import { callApi, type CallOptions, type Method } from "./api-client.ts";
import { ACCESS_COOKIE } from "./tokens.ts";

export async function accessToken(): Promise<string | undefined> {
  return (await cookies()).get(ACCESS_COOKIE)?.value;
}

/** For pages: the data, or a redirect to /login (401), the 404 page, or the error page. */
export async function loadFromApi<T>(
  method: Method,
  route: string,
  options: Omit<CallOptions, "token"> = {},
): Promise<T> {
  const token = await accessToken();
  if (!token) redirect("/login");
  const result = await callApi<T>(method, route, { ...options, token });
  if (result.ok) return result.data;
  if (result.status === 401) redirect("/login");
  if (result.status === 404) notFound();
  throw new Error(`API ${method} ${route} answered ${result.status}`);
}

/** For Server Actions: the raw result. A missing session or a 401 sends the user to /login. */
export async function sendToApi<T = unknown>(
  method: Method,
  route: string,
  options: Omit<CallOptions, "token"> = {},
) {
  const token = await accessToken();
  if (!token) redirect("/login");
  const result = await callApi<T>(method, route, { ...options, token });
  if (result.status === 401) redirect("/login");
  return result;
}
