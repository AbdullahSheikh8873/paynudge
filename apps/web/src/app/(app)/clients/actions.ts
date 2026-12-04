"use server";
// Create, edit and archive clients (US-02). The API checks the token and returns 404 for a
// client of another user (FR-02), so a tampered id in a form gets nothing.
import { notFound, redirect } from "next/navigation";

import { sendToApi } from "@/lib/api";
import { fieldErrors, isUuid, text, UNAVAILABLE, type FormState } from "@/lib/forms";

function clientValues(form: FormData) {
  return { name: text(form, "name"), email: text(form, "email"), company: text(form, "company") };
}

function failure(status: number, data: unknown, values: Record<string, string>): FormState {
  if (status === 422) return { values, fieldErrors: fieldErrors(data) };
  return { values, error: UNAVAILABLE };
}

export async function createClient(_previous: FormState, form: FormData): Promise<FormState> {
  const values = clientValues(form);
  const result = await sendToApi("POST", "/v1/clients", {
    body: { name: values.name, email: values.email, company: values.company || null },
  });
  if (!result.ok) return failure(result.status, result.data, values);
  redirect("/clients");
}

export async function updateClient(
  clientId: string,
  _previous: FormState,
  form: FormData,
): Promise<FormState> {
  if (!isUuid(clientId)) notFound();
  const values = clientValues(form);
  const result = await sendToApi("PATCH", "/v1/clients/{id}", {
    params: { id: clientId },
    // An empty company clears it (PATCH accepts null for company).
    body: { name: values.name, email: values.email, company: values.company || null },
  });
  if (result.status === 404) notFound();
  if (!result.ok) return failure(result.status, result.data, values);
  redirect("/clients");
}

export async function archiveClient(clientId: string): Promise<void> {
  if (!isUuid(clientId)) notFound();
  const result = await sendToApi("DELETE", "/v1/clients/{id}", { params: { id: clientId } });
  if (result.status === 404) notFound();
  if (!result.ok) throw new Error(`archive failed with status ${result.status}`);
  redirect("/clients");
}
