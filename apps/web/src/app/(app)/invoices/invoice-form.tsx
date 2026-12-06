"use client";

import Link from "next/link";
import { useActionState, useState } from "react";

import { Field, FormError } from "@/components/field";
import type { LineValues } from "@/lib/invoice-form";

import type { InvoiceFormState } from "./actions";

type ClientOption = { id: string; name: string };

type Props = {
  action: (previous: InvoiceFormState, form: FormData) => Promise<InvoiceFormState>;
  clients: ClientOption[];
  currencies: string[];
  defaults: { currency: string; issue_date: string; due_date: string };
};

const EMPTY_LINE: LineValues = { description: "", quantity: "1", unit_price: "" };

export function InvoiceForm({ action, clients, currencies, defaults }: Props) {
  const [state, formAction, pending] = useActionState(action, {});
  const errors = state.fieldErrors ?? {};
  const values = state.values ?? { client_id: "", ...defaults };
  // A new key after each answer from the server remounts the form, so every field and line row
  // shows the values that were sent back (React would otherwise keep or reset them).
  const formKey = JSON.stringify(state.lines ?? null) + JSON.stringify(state.fieldErrors ?? null);

  return (
    <form key={formKey} action={formAction} className="form wide">
      <FormError message={state.error ?? errors._form} />
      <div className="field">
        <label htmlFor="client_id">Client</label>
        <select
          id="client_id"
          name="client_id"
          required
          defaultValue={values.client_id}
          aria-invalid={errors.client_id ? true : undefined}
          aria-describedby={errors.client_id ? "client_id-error" : undefined}
        >
          <option value="">Choose a client</option>
          {clients.map((client) => (
            <option key={client.id} value={client.id}>
              {client.name}
            </option>
          ))}
        </select>
        {errors.client_id && (
          <small id="client_id-error" className="field-error">
            {errors.client_id}
          </small>
        )}
      </div>
      <div className="field-row">
        <div className="field">
          <label htmlFor="currency">Currency</label>
          <select
            id="currency"
            name="currency"
            defaultValue={values.currency}
            aria-invalid={errors.currency ? true : undefined}
            aria-describedby={errors.currency ? "currency-error" : undefined}
          >
            {currencies.map((code) => (
              <option key={code}>{code}</option>
            ))}
          </select>
          {errors.currency && (
            <small id="currency-error" className="field-error">
              {errors.currency}
            </small>
          )}
        </div>
        <Field
          label="Issue date"
          name="issue_date"
          type="date"
          required
          defaultValue={values.issue_date}
          error={errors.issue_date}
        />
        <Field
          label="Due date"
          name="due_date"
          type="date"
          required
          defaultValue={values.due_date}
          error={errors.due_date}
        />
      </div>
      <LineItemsEditor
        initial={state.lines?.length ? state.lines : [EMPTY_LINE]}
        errors={errors}
      />
      <p className="hint">
        Prices use a dot for decimals (12.50). The total is calculated when the invoice is saved.
      </p>
      <div className="actions">
        <button type="submit" disabled={pending}>
          {pending ? "Saving…" : "Save draft"}
        </button>
        <Link href="/invoices">Cancel</Link>
      </div>
    </form>
  );
}

function LineItemsEditor({
  initial,
  errors,
}: {
  initial: LineValues[];
  errors: Record<string, string>;
}) {
  // Each row gets a stable id so that removing a row keeps the others' typed text.
  const [rows, setRows] = useState(() => initial.map((line, i) => ({ id: i, line })));
  const [nextId, setNextId] = useState(initial.length);

  return (
    <fieldset className="line-items">
      <legend>Lines</legend>
      {errors.line_items && (
        <p role="alert" className="field-error">
          {errors.line_items}
        </p>
      )}
      <table>
        <thead>
          <tr>
            <th scope="col">Description</th>
            <th scope="col">Quantity</th>
            <th scope="col">Unit price</th>
            <th scope="col">
              <span className="visually-hidden">Remove</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map(({ id, line }, i) => {
            const at = `line_items.${i}`;
            const lineErrors = [
              errors[`${at}.description`],
              errors[`${at}.quantity`],
              errors[`${at}.unit_price_cents`],
              errors[at],
            ].filter(Boolean);
            return (
              <tr key={id}>
                <td>
                  <input
                    name="description"
                    aria-label={`Line ${i + 1} description`}
                    maxLength={500}
                    defaultValue={line.description}
                    aria-invalid={errors[`${at}.description`] ? true : undefined}
                  />
                  {lineErrors.map((message) => (
                    <small key={message} className="field-error block">
                      {message}
                    </small>
                  ))}
                </td>
                <td>
                  <input
                    name="quantity"
                    aria-label={`Line ${i + 1} quantity`}
                    inputMode="decimal"
                    size={6}
                    defaultValue={line.quantity}
                    aria-invalid={errors[`${at}.quantity`] ? true : undefined}
                  />
                </td>
                <td>
                  <input
                    name="unit_price"
                    aria-label={`Line ${i + 1} unit price`}
                    inputMode="decimal"
                    size={10}
                    defaultValue={line.unit_price}
                    aria-invalid={errors[`${at}.unit_price_cents`] ? true : undefined}
                  />
                </td>
                <td>
                  {rows.length > 1 && (
                    <button
                      type="button"
                      className="link-button"
                      onClick={() => setRows(rows.filter((row) => row.id !== id))}
                    >
                      Remove
                    </button>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <button
        type="button"
        className="secondary"
        onClick={() => {
          setRows([...rows, { id: nextId, line: EMPTY_LINE }]);
          setNextId(nextId + 1);
        }}
      >
        Add line
      </button>
    </fieldset>
  );
}
