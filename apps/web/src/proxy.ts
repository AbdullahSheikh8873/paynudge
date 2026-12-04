// Runs before every page except /login, /register, the public invoice pages /i/<token>,
// /healthz and static files.
// - No access cookie but a refresh cookie: get a new access token from the API, set it on the
//   response and pass it on to the page being rendered, so the user never sees the 15-minute
//   expiry.
// - Neither cookie, or a refused refresh token: send the user to /login?next=<this page>.
// This is a convenience, not the security check: the API checks the token on every call.
import { NextResponse, type NextRequest } from "next/server";

import { callApi } from "@/lib/api-client";
import { ACCESS_COOKIE, cookieMaxAge, cookieOptions, REFRESH_COOKIE } from "@/lib/tokens";

const PUBLIC_PATHS = new Set(["/login", "/register"]);
// The client's invoice page (US-05): the token in the URL is the key, not a login.
const PUBLIC_PREFIX = "/i/";

export async function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  if (PUBLIC_PATHS.has(pathname) || pathname.startsWith(PUBLIC_PREFIX)) return NextResponse.next();
  if (request.cookies.has(ACCESS_COOKIE)) return NextResponse.next();

  const refreshToken = request.cookies.get(REFRESH_COOKIE)?.value;
  if (!refreshToken) return toLogin(request);

  const result = await callApi<{ access_token: string }>("POST", "/v1/auth/refresh", {
    body: { refresh_token: refreshToken },
  });
  const maxAge = result.ok ? cookieMaxAge(result.data.access_token) : 0;
  if (result.ok && maxAge > 0) {
    request.cookies.set(ACCESS_COOKIE, result.data.access_token); // for this render
    const response = NextResponse.next({ request: { headers: new Headers(request.headers) } });
    response.cookies.set(ACCESS_COOKIE, result.data.access_token, cookieOptions(maxAge));
    return response;
  }

  const response = toLogin(request);
  // Expired, signed with an old JWT_SECRET, or the user is gone: forget it. On any other
  // failure (API down) keep it, so the session survives a short outage.
  if (result.status === 401) response.cookies.delete(REFRESH_COOKIE);
  return response;
}

function toLogin(request: NextRequest) {
  const url = new URL("/login", request.url);
  const next = request.nextUrl.pathname + request.nextUrl.search;
  if (next !== "/") url.searchParams.set("next", next);
  return NextResponse.redirect(url);
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|healthz).*)"],
};
