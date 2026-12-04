// The client's view of an invoice (US-05): no account, the 256-bit token in the URL is the key.
// - The token is checked for shape before any API call, and it is never logged: the API call is
//   logged by its route template (/v1/public/invoices/{token}), as every other call.
// - next.config.ts sends `Referrer-Policy: no-referrer` and `X-Robots-Tag: noindex` for /i/*,
//   and the page is rendered per request, so Next.js sends `Cache-Control: no-store`.
// - The API returns no ids and no email addresses, so the page cannot show any.
// - proxy.ts lets /i/* through without a login.
import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { callApi } from "@/lib/api-client";
import { formatDate } from "@/lib/dates";
import { isPublicToken } from "@/lib/forms";
import { formatAmount } from "@/lib/money";

export const metadata: Metadata = {
  title: "Invoice",
  robots: { index: false, follow: false },
  referrer: "no-referrer",
};

/** `GET /v1/public/invoices/{token}`: what the client may see, nothing more. */
type PublicInvoice = {
  number: string;
  status: "draft" | "sent" | "overdue" | "paid";
  from_name: string;
  client_name: string;
  currency: string;
  minor_units: number;
  total_cents: number;
  issue_date: string;
  due_date: string;
  line_items: Array<{
    description: string;
    quantity: string;
    unit_price_cents: number;
    amount_cents: number;
  }>;
};

export default async function PublicInvoicePage({
  params,
}: {
  params: Promise<{ token: string }>;
}) {
  const { token } = await params;
  if (!isPublicToken(token)) notFound();
  const result = await callApi<PublicInvoice>("GET", "/v1/public/invoices/{token}", {
    params: { token },
  });
  if (result.status === 404) notFound();
  if (!result.ok) throw new Error(`API public invoice answered ${result.status}`);
  const invoice = result.data;
  const money = (cents: number) => formatAmount(cents, invoice.currency, invoice.minor_units);
  const due = formatDate(invoice.due_date);

  return (
    <article className="public-invoice">
      <header>
        <p className="hint">Invoice from</p>
        <h1>{invoice.from_name}</h1>
      </header>

      {invoice.status === "paid" ? (
        <p className="notice paid">This invoice is paid. Thank you.</p>
      ) : invoice.status === "overdue" ? (
        <p className="notice overdue">
          {money(invoice.total_cents)} was due on {due}.
        </p>
      ) : (
        <p className="notice">
          {money(invoice.total_cents)} is due on {due}.
        </p>
      )}

      <dl className="facts">
        <dt>Invoice</dt>
        <dd>{invoice.number}</dd>
        <dt>Billed to</dt>
        <dd>{invoice.client_name}</dd>
        <dt>Issued</dt>
        <dd>{formatDate(invoice.issue_date)}</dd>
        <dt>Due</dt>
        <dd>{due}</dd>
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
          {invoice.line_items.map((line, i) => (
            <tr key={i}>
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

      <p className="hint">
        Questions about this invoice? Reply to the email it came with to reach {invoice.from_name}.
      </p>
    </article>
  );
}
