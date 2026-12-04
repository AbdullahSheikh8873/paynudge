/** The FR-05 statuses. `overdue` is set by the scheduler once the due date has passed. */
export const INVOICE_STATUSES = ["draft", "sent", "overdue", "paid"] as const;
export type InvoiceStatus = (typeof INVOICE_STATUSES)[number];

export function isInvoiceStatus(value: unknown): value is InvoiceStatus {
  return typeof value === "string" && (INVOICE_STATUSES as readonly string[]).includes(value);
}

export const STATUS_LABELS: Record<InvoiceStatus, string> = {
  draft: "Draft",
  sent: "Sent",
  overdue: "Overdue",
  paid: "Paid",
};

/** An invoice as `GET /v1/invoices` returns it. Amounts are integer minor units. */
export type InvoiceSummary = {
  id: string;
  number: string;
  client_id: string;
  currency: string;
  minor_units: number;
  total_cents: number;
  issue_date: string;
  due_date: string;
  status: InvoiceStatus;
  paused: boolean;
  sent_at: string | null;
  paid_at: string | null;
  created_at: string;
};

export type LineItem = {
  id: string;
  position: number;
  description: string;
  quantity: string;
  unit_price_cents: number;
  amount_cents: number;
};

/** `GET /v1/invoices/{id}` adds the line items. */
export type Invoice = InvoiceSummary & { line_items: LineItem[] };
