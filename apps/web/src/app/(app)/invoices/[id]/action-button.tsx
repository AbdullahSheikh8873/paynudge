"use client";

import { useActionState } from "react";

import { FormError } from "@/components/field";
import type { FormState } from "@/lib/forms";

type Props = {
  action: (previous: FormState) => Promise<FormState>;
  label: string;
  pendingLabel: string;
  /** Asked before an action that cannot be undone (sending an email, marking paid). */
  confirm?: string;
  className?: string;
};

/** One action on an invoice: a form with a single button, and its error message if it fails. */
export function ActionButton({ action, label, pendingLabel, confirm, className }: Props) {
  const [state, formAction, pending] = useActionState(action, {});
  return (
    <form action={formAction} className="action-form">
      <button
        type="submit"
        className={className}
        disabled={pending}
        onClick={(event) => {
          if (confirm && !window.confirm(confirm)) event.preventDefault();
        }}
      >
        {pending ? pendingLabel : label}
      </button>
      <FormError message={state.error} />
    </form>
  );
}
