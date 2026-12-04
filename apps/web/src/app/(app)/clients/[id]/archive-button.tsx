"use client";

import { useFormStatus } from "react-dom";

/** Asks for confirmation, because there is no "unarchive" in the API. */
export function ArchiveButton({ name }: { name: string }) {
  const { pending } = useFormStatus();
  return (
    <button
      type="submit"
      className="danger"
      disabled={pending}
      onClick={(event) => {
        if (!window.confirm(`Archive ${name}?`)) event.preventDefault();
      }}
    >
      {pending ? "Archiving…" : "Archive client"}
    </button>
  );
}
