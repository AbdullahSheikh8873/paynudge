import type { Metadata } from "next";
import Link from "next/link";

import type { Client } from "@/app/(app)/clients/types";
import { loadFromApi } from "@/lib/api";
import { todayUtc } from "@/lib/dates";
import { currencyCodes } from "@/lib/money";

import { createInvoice } from "../actions";
import { InvoiceForm } from "../invoice-form";

export const metadata: Metadata = { title: "New invoice" };

const DAY_MS = 24 * 60 * 60 * 1000;

export default async function NewInvoicePage() {
  // Active clients only: the API refuses an invoice for an archived client (409).
  const clients = await loadFromApi<Client[]>("GET", "/v1/clients");
  const now = new Date();

  return (
    <section>
      <h1>New invoice</h1>
      {clients.length === 0 ? (
        <p className="empty">
          An invoice needs a client. <Link href="/clients/new">Add a client</Link> first.
        </p>
      ) : (
        <>
          <p>
            The invoice is saved as a draft. Nothing is emailed until you press Send on the next
            page.
          </p>
          <InvoiceForm
            action={createInvoice}
            clients={clients.map(({ id, name }) => ({ id, name }))}
            currencies={currencyCodes()}
            defaults={{
              currency: "EUR",
              issue_date: todayUtc(now),
              due_date: todayUtc(new Date(now.getTime() + 14 * DAY_MS)),
            }}
          />
        </>
      )}
    </section>
  );
}
