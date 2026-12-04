"use client";

import Link from "next/link";
import { useActionState } from "react";

import { Field, FormError } from "@/components/field";
import type { FormState } from "@/lib/forms";

import type { Client } from "./types";

type Props = {
  action: (previous: FormState, form: FormData) => Promise<FormState>;
  client?: Client;
  submitLabel: string;
};

export function ClientForm({ action, client, submitLabel }: Props) {
  const [state, formAction, pending] = useActionState(action, {});
  const errors = state.fieldErrors ?? {};
  const values = state.values ?? {
    name: client?.name ?? "",
    email: client?.email ?? "",
    company: client?.company ?? "",
  };
  return (
    <form action={formAction} className="form">
      <FormError message={state.error ?? errors._form} />
      <Field
        label="Name"
        name="name"
        required
        maxLength={200}
        defaultValue={values.name}
        error={errors.name}
      />
      <Field
        label="Email"
        name="email"
        type="email"
        required
        defaultValue={values.email}
        error={errors.email}
        hint="Invoices and reminders are sent to this address."
      />
      <Field
        label="Company (optional)"
        name="company"
        maxLength={200}
        defaultValue={values.company}
        error={errors.company}
      />
      <div className="actions">
        <button type="submit" disabled={pending}>
          {pending ? "Saving…" : submitLabel}
        </button>
        <Link href="/clients">Cancel</Link>
      </div>
    </form>
  );
}
