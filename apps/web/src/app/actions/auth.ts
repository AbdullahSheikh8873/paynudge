"use server";
// Register, log in and log out (US-01). The tokens from the API go straight into httpOnly
// cookies and are never sent to the browser's JavaScript (ADR 0011).
import { cookies, headers } from "next/headers";
import { redirect } from "next/navigation";

import { callApi } from "@/lib/api-client";
import { browserAddress, FORWARDED_FOR } from "@/lib/client-ip";
import {
  fieldErrors,
  rawText,
  safeNextPath,
  text,
  UNAVAILABLE,
  type FormState,
} from "@/lib/forms";
import { log } from "@/lib/log";
import { ACCESS_COOKIE, cookieMaxAge, cookieOptions, REFRESH_COOKIE } from "@/lib/tokens";

type TokenPair = { access_token: string; refresh_token: string; expires_in: number };

const TOO_MANY = "Too many attempts. Wait a minute and try again.";

/** So the API's per-address limits count this browser, not the web container (ADR 0013). */
async function clientIp(): Promise<string | undefined> {
  return browserAddress((await headers()).get(FORWARDED_FOR));
}

async function logIn(email: string, password: string): Promise<number> {
  const result = await callApi<TokenPair>("POST", "/v1/auth/login", {
    body: { email, password },
    clientIp: await clientIp(),
  });
  if (!result.ok) return result.status;
  const accessAge = cookieMaxAge(result.data.access_token);
  const refreshAge = cookieMaxAge(result.data.refresh_token);
  if (accessAge === 0 || refreshAge === 0) return 0;
  const jar = await cookies();
  jar.set(ACCESS_COOKIE, result.data.access_token, cookieOptions(accessAge));
  jar.set(REFRESH_COOKIE, result.data.refresh_token, cookieOptions(refreshAge));
  return result.status;
}

export async function login(_previous: FormState, form: FormData): Promise<FormState> {
  const email = text(form, "email");
  const password = rawText(form, "password");
  const values = { email }; // the password is never sent back to the page
  if (!email || !password) return { values, error: "Enter your email and password." };

  const status = await logIn(email, password);
  if (status === 200) redirect(safeNextPath(text(form, "next")));
  if (status === 401) return { values, error: "Invalid email or password." };
  if (status === 422) return { values, error: "Enter a valid email address." };
  if (status === 429) return { values, error: TOO_MANY };
  return { values, error: UNAVAILABLE };
}

export async function register(_previous: FormState, form: FormData): Promise<FormState> {
  const name = text(form, "name");
  const businessName = text(form, "business_name");
  const email = text(form, "email");
  const password = rawText(form, "password");
  const values = { name, business_name: businessName, email };

  if (password !== rawText(form, "confirm_password")) {
    return { values, fieldErrors: { confirm_password: "The two passwords do not match." } };
  }
  const result = await callApi("POST", "/v1/auth/register", {
    body: { name, email, password, ...(businessName ? { business_name: businessName } : {}) },
    clientIp: await clientIp(),
  });
  if (result.status === 409) {
    return { values, fieldErrors: { email: "An account with this email already exists." } };
  }
  if (result.status === 422) return { values, fieldErrors: fieldErrors(result.data) };
  if (result.status === 429) return { values, error: TOO_MANY };
  if (!result.ok) return { values, error: UNAVAILABLE };

  // The account exists now. Log in straight away; if that fails, the login page says so.
  if ((await logIn(email, password)) !== 200) redirect("/login?registered=1");
  redirect("/");
}

export async function logout(): Promise<void> {
  // Only this browser forgets the tokens. A copied refresh token stays valid until it expires
  // (ADR 0006).
  const jar = await cookies();
  jar.delete(ACCESS_COOKIE);
  jar.delete(REFRESH_COOKIE);
  log("INFO", "logout");
  redirect("/login");
}
