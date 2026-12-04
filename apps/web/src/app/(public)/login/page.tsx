import type { Metadata } from "next";
import Link from "next/link";

import { safeNextPath } from "@/lib/forms";

import { LoginForm } from "./login-form";

export const metadata: Metadata = { title: "Log in" };

type SearchParams = Promise<{ next?: string | string[]; registered?: string }>;

export default async function LoginPage({ searchParams }: { searchParams: SearchParams }) {
  const { next, registered } = await searchParams;
  return (
    <>
      <h1>Log in</h1>
      {registered && <p className="notice">Your account was created. Log in to continue.</p>}
      <LoginForm next={safeNextPath(next)} />
      <p>
        No account yet? <Link href="/register">Create one</Link>
      </p>
    </>
  );
}
