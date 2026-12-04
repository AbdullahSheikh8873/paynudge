import type { Metadata } from "next";

import { createClient } from "../actions";
import { ClientForm } from "../client-form";

export const metadata: Metadata = { title: "New client" };

export default function NewClientPage() {
  return (
    <section>
      <h1>New client</h1>
      <ClientForm action={createClient} submitLabel="Create client" />
    </section>
  );
}
