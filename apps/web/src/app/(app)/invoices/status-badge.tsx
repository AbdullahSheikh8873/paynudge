import { STATUS_LABELS, type InvoiceStatus } from "./types";

export function StatusBadge({ status, paused }: { status: InvoiceStatus; paused?: boolean }) {
  return (
    <>
      <span className={`badge badge-${status}`}>{STATUS_LABELS[status]}</span>
      {paused && <span className="badge badge-paused">Reminders paused</span>}
    </>
  );
}
