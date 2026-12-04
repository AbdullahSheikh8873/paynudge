import Link from "next/link";
import type { ReactNode } from "react";

import { logout } from "@/app/actions/auth";

export default function AppLayout({ children }: { children: ReactNode }) {
  return (
    <>
      <header className="topbar">
        <Link href="/" className="brand">
          PayNudge
        </Link>
        <nav aria-label="Main">
          <Link href="/">Dashboard</Link>
          <Link href="/invoices">Invoices</Link>
          <Link href="/clients">Clients</Link>
        </nav>
        <form action={logout}>
          <button type="submit" className="link-button">
            Log out
          </button>
        </form>
      </header>
      <main className="page">{children}</main>
    </>
  );
}
