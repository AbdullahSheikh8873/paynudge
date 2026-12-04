import type { ReactNode } from "react";

/** The client-facing pages: no navigation, no login, no link into the freelancer's app. */
export default function PublicInvoiceLayout({ children }: { children: ReactNode }) {
  return (
    <main className="page">
      <p className="brand">PayNudge</p>
      {children}
    </main>
  );
}
