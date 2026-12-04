"use server";
// Create an invoice (US-03) and the four actions on it: send (US-04), mark paid (US-07), pause
// and resume reminders (US-09). The API checks the token, returns 404 for another user's
// invoice (FR-02) and enforces the FR-05 status machine; a refused transition is a 409.
import { notFound, redirect } from "next/navigation";

import { sendToApi } from "@/lib/api";
import { apiMessage, fieldErrors, isUuid, UNAVAILABLE, type FormState } from "@/lib/forms";
import { parseInvoiceForm, type LineValues } from "@/lib/invoice-form";

import type { Invoice } from "./types";

export type InvoiceFormState = FormState & { lines?: LineValues[] };

export async function createInvoice(
  _previous: InvoiceFormState,
  form: FormData,
): Promise<InvoiceFormState> {
  const parsed = parseInvoiceForm(form);
  const kept = { values: parsed.values, lines: parsed.lines };
  if (!parsed.ok) return { ...kept, fieldErrors: parsed.errors };

  const result = await sendToApi<Invoice>("POST", "/v1/invoices", { body: parsed.body });
  if (result.ok) redirect(`/invoices/${result.data.id}`);
  if (result.status === 422) return { ...kept, fieldErrors: fieldErrors(result.data) };
  // 404: the client is gone or belongs to someone else; 409: the client was archived meanwhile.
  if (result.status === 404) return { ...kept, fieldErrors: { client_id: "Choose a client." } };
  if (result.status === 409) {
    return { ...kept, fieldErrors: { client_id: "This client is archived. Choose another one." } };
  }
  return { ...kept, error: UNAVAILABLE };
}

const ACTIONS = {
  send: "/v1/invoices/{id}/send",
  "mark-paid": "/v1/invoices/{id}/mark-paid",
  pause: "/v1/invoices/{id}/pause",
  resume: "/v1/invoices/{id}/resume",
} as const;

export type InvoiceAction = keyof typeof ACTIONS;

/**
 * One of the four action buttons on the invoice page. Errors are shown next to the button.
 * useActionState also passes the previous state and the (empty) form data; neither is needed.
 */
export async function invoiceAction(invoiceId: string, action: InvoiceAction): Promise<FormState> {
  if (!isUuid(invoiceId) || !Object.hasOwn(ACTIONS, action)) notFound();
  const result = await sendToApi<Invoice>("POST", ACTIONS[action], { params: { id: invoiceId } });
  if (result.status === 404) notFound();
  if (result.ok) redirect(`/invoices/${invoiceId}`);
  // 409 (the invoice changed meanwhile, or its client is archived) and 502 (the email could not
  // be sent; the invoice stays a draft) carry a short message written by our API.
  if (result.status === 409 || result.status === 502) {
    return { error: apiMessage(result.data) ?? UNAVAILABLE };
  }
  return { error: UNAVAILABLE };
}
