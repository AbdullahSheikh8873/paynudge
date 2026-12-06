import type { Metadata } from "next";
import Link from "next/link";

import { loadFromApi } from "@/lib/api";
import { formatAmount } from "@/lib/money";

export const metadata: Metadata = { title: "Dashboard" };

/** `GET /v1/dashboard` (US-08). Amounts are never converted, so there is one total per currency. */
type Dashboard = {
  outstanding: Array<{ currency: string; minor_units: number; total_cents: number; invoices: number }>;
  overdue_count: number;
  reminders_sent: number;
};

export default async function DashboardPage() {
  const dashboard = await loadFromApi<Dashboard>("GET", "/v1/dashboard");

  return (
    <section>
      <div className="heading-row">
        <h1>Dashboard</h1>
        <Link href="/invoices/new" className="button">
          New invoice
        </Link>
      </div>
      <div className="tiles">
        <div className="tile">
          <h2>Outstanding</h2>
          {dashboard.outstanding.length === 0 ? (
            <p className="tile-value">Nothing owed</p>
          ) : (
            <ul className="plain">
              {dashboard.outstanding.map((line) => (
                <li key={line.currency}>
                  <span className="tile-value">
                    {formatAmount(line.total_cents, line.currency, line.minor_units)}
                  </span>{" "}
                  <span className="hint">
                    {line.invoices} {line.invoices === 1 ? "invoice" : "invoices"}
                  </span>
                </li>
              ))}
            </ul>
          )}
          <Link href="/invoices">See invoices</Link>
        </div>
        <div className="tile">
          <h2>Overdue invoices</h2>
          <p className="tile-value">{dashboard.overdue_count}</p>
          <Link href="/invoices?status=overdue">See overdue invoices</Link>
        </div>
        <div className="tile">
          <h2>Reminders sent</h2>
          <p className="tile-value">{dashboard.reminders_sent}</p>
          <span className="hint">Sent automatically: 3 days before, on, and 3 and 7 days after the due date.</span>
        </div>
      </div>
    </section>
  );
}
