import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import type { Client } from "@/app/(app)/clients/types";
import { loadFromApi } from "@/lib/api";
import { formatDate } from "@/lib/dates";
import { isUuid } from "@/lib/forms";
import { formatAmount } from "@/lib/money";

import { invoiceAction } from "../actions";
import { StatusBadge } from "../status-badge";
import type { Invoice } from "../types";

import { ActionButton } from "./action-button";

export const metadata: Metadata = { title: "Invoice" };

export default async function InvoicePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!isUuid(id)) notFound();
  // Another user's invoice is a 404 from the API, which becomes the 404 page here (FR-02).
  const invoice = await loadFromApi<Invoice>("GET", "/v1/invoices/{id}", { params: { id } });
  const client = await loadFromApi<Client>("GET", "/v1/clients/{id}", {
    params: { id: invoice.client_id },
  });
  const money = (cents: number) => formatAmount(cents, invoice.currency, invoice.minor_units);
  const open = invoice.status === "sent" || invoice.status === "overdue";

  return (
    <section>
      <div className="heading-row">
        <h1>
          Invoice {invoice.number} <StatusBadge status={invoice.status} paused={invoice.paused} />
        </h1>
        <Link href="/invoices">All invoices</Link>
      </div>

      <dl className="facts">
        <dt>Client</dt>
        <dd>
          <Link href={`/clients/${client.id}`}>{client.name}</Link>
          {client.archived_at && " (archived)"}
        </dd>
        <dt>Issued</dt>
        <dd>{formatDate(invoice.issue_date)}</dd>
        <dt>Due</dt>
        <dd>{formatDate(invoice.due_date)}</dd>
        {invoice.sent_at && (
          <>
            <dt>Sent</dt>
            <dd>{formatDate(invoice.sent_at)}</dd>
          </>
        )}
        {invoice.paid_at && (
          <>
            <dt>Paid</dt>
            <dd>{formatDate(invoice.paid_at)}</dd>
          </>
        )}
      </dl>

      <table>
        <thead>
          <tr>
            <th scope="col">Description</th>
            <th scope="col" className="num">
              Quantity
            </th>
            <th scope="col" className="num">
              Unit price
            </th>
            <th scope="col" className="num">
              Amount
            </th>
          </tr>
        </thead>
        <tbody>
          {invoice.line_items.map((line) => (
            <tr key={line.id}>
              <td>{line.description}</td>
              <td className="num">{line.quantity}</td>
              <td className="num">{money(line.unit_price_cents)}</td>
              <td className="num">{money(line.amount_cents)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <th scope="row" colSpan={3}>
              Total
            </th>
            <td className="num total">{money(invoice.total_cents)}</td>
          </tr>
        </tfoot>
      </table>

      <div className="invoice-actions">
        {invoice.status === "draft" && (
          <>
            <p>
              Sending emails {client.name} a link to this invoice and schedules four reminders: 3
              days before the due date, on it, and 3 and 7 days after.
            </p>
            {client.archived_at ? (
              <p className="notice">This client is archived, so the invoice cannot be sent.</p>
            ) : (
              <ActionButton
                action={invoiceAction.bind(null, invoice.id, "send")}
                label="Send invoice"
                pendingLabel="Sending…"
                confirm={`Email invoice ${invoice.number} to ${client.name}?`}
              />
            )}
          </>
        )}
        {open && (
          <>
            <p>
              {invoice.paused
                ? "Reminders are paused. Resuming brings back only the reminders still in the future."
                : "Reminders are sent automatically until the invoice is marked paid."}
            </p>
            <div className="actions">
              <ActionButton
                action={invoiceAction.bind(null, invoice.id, "mark-paid")}
                label="Mark paid"
                pendingLabel="Saving…"
                confirm={`Mark invoice ${invoice.number} as paid? Its remaining reminders are cancelled.`}
              />
              {invoice.paused ? (
                <ActionButton
                  action={invoiceAction.bind(null, invoice.id, "resume")}
                  label="Resume reminders"
                  pendingLabel="Resuming…"
                  className="secondary"
                />
              ) : (
                <ActionButton
                  action={invoiceAction.bind(null, invoice.id, "pause")}
                  label="Pause reminders"
                  pendingLabel="Pausing…"
                  className="secondary"
                />
              )}
            </div>
          </>
        )}
        {invoice.status === "paid" && <p>Paid. No more reminders will be sent.</p>}
      </div>
    </section>
  );
}
