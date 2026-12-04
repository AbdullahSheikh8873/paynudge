import type { Metadata } from "next";
import Link from "next/link";

import type { Client } from "@/app/(app)/clients/types";
import { loadFromApi } from "@/lib/api";
import { formatDate } from "@/lib/dates";
import { formatAmount } from "@/lib/money";

import { StatusBadge } from "./status-badge";
import { INVOICE_STATUSES, isInvoiceStatus, STATUS_LABELS, type InvoiceSummary } from "./types";

export const metadata: Metadata = { title: "Invoices" };

type SearchParams = Promise<{ status?: string | string[] }>;

export default async function InvoicesPage({ searchParams }: { searchParams: SearchParams }) {
  const requested = (await searchParams).status;
  // An unknown status shows every invoice instead of an API error.
  const status = isInvoiceStatus(requested) ? requested : undefined;
  const [invoices, clients] = await Promise.all([
    loadFromApi<InvoiceSummary[]>("GET", "/v1/invoices", { query: status ? { status } : {} }),
    // Archived clients too: their invoices are kept and still listed.
    loadFromApi<Client[]>("GET", "/v1/clients", { query: { include_archived: "true" } }),
  ]);
  const clientNames = new Map(clients.map((client) => [client.id, client.name]));

  return (
    <section>
      <div className="heading-row">
        <h1>Invoices</h1>
        <Link href="/invoices/new" className="button">
          New invoice
        </Link>
      </div>
      <nav aria-label="Filter by status" className="filters">
        <Link href="/invoices" aria-current={status ? undefined : "page"}>
          All
        </Link>
        {INVOICE_STATUSES.map((value) => (
          <Link
            key={value}
            href={`/invoices?status=${value}`}
            aria-current={status === value ? "page" : undefined}
          >
            {STATUS_LABELS[value]}
          </Link>
        ))}
      </nav>
      {invoices.length === 0 ? (
        <p className="empty">
          {status ? "No invoices with this status." : "No invoices yet. Create your first one."}
        </p>
      ) : (
        <table>
          <thead>
            <tr>
              <th scope="col">Number</th>
              <th scope="col">Client</th>
              <th scope="col">Issued</th>
              <th scope="col">Due</th>
              <th scope="col" className="num">
                Total
              </th>
              <th scope="col">Status</th>
            </tr>
          </thead>
          <tbody>
            {invoices.map((invoice) => (
              <tr key={invoice.id}>
                <td>
                  <Link href={`/invoices/${invoice.id}`}>{invoice.number}</Link>
                </td>
                <td>{clientNames.get(invoice.client_id) ?? "—"}</td>
                <td>{formatDate(invoice.issue_date)}</td>
                <td>{formatDate(invoice.due_date)}</td>
                <td className="num">
                  {formatAmount(invoice.total_cents, invoice.currency, invoice.minor_units)}
                </td>
                <td>
                  <StatusBadge status={invoice.status} paused={invoice.paused} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
