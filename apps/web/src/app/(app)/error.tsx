"use client";

// Shown when a page cannot load its data, for example while the API is down. The details stay
// in the server log; the browser only gets the digest that links the two.
export default function AppError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <section>
      <h1>Something went wrong</h1>
      <p>PayNudge could not load this page. Try again in a moment.</p>
      {error.digest && <p className="hint">Reference: {error.digest}</p>}
      <button type="button" onClick={reset}>
        Try again
      </button>
    </section>
  );
}
