"use client";

// The public invoice page could not load (the API is down). Details stay in the server log.
export default function PublicInvoiceError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <section>
      <h1>The invoice cannot be shown right now</h1>
      <p>Try again in a moment.</p>
      {error.digest && <p className="hint">Reference: {error.digest}</p>}
      <button type="button" onClick={reset}>
        Try again
      </button>
    </section>
  );
}
