"use client";

import { useActionState } from "react";

import { register } from "@/app/actions/auth";
import { Field, FormError } from "@/components/field";
import type { FormState } from "@/lib/forms";

const initial: FormState = {};

export function RegisterForm() {
  const [state, action, pending] = useActionState(register, initial);
  const errors = state.fieldErrors ?? {};
  return (
    <form action={action} className="form">
      <FormError message={state.error ?? errors._form} />
      <Field
        label="Your name"
        name="name"
        autoComplete="name"
        required
        maxLength={100}
        defaultValue={state.values?.name}
        error={errors.name}
      />
      <Field
        label="Business name (optional)"
        name="business_name"
        autoComplete="organization"
        maxLength={100}
        defaultValue={state.values?.business_name}
        error={errors.business_name}
      />
      <Field
        label="Email"
        name="email"
        type="email"
        autoComplete="email"
        required
        defaultValue={state.values?.email}
        error={errors.email}
      />
      <Field
        label="Password"
        name="password"
        type="password"
        autoComplete="new-password"
        required
        minLength={10}
        maxLength={128}
        hint="At least 10 characters."
        error={errors.password}
      />
      <Field
        label="Repeat the password"
        name="confirm_password"
        type="password"
        autoComplete="new-password"
        required
        error={errors.confirm_password}
      />
      <button type="submit" disabled={pending}>
        {pending ? "Creating…" : "Create account"}
      </button>
    </form>
  );
}
