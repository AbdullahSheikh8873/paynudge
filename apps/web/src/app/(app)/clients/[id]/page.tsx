import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { loadFromApi } from "@/lib/api";
import { isUuid } from "@/lib/forms";

import { archiveClient, updateClient } from "../actions";
import { ClientForm } from "../client-form";
import type { Client } from "../types";

import { ArchiveButton } from "./archive-button";

export const metadata: Metadata = { title: "Edit client" };

const dateFormat = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeZone: "UTC" });

export default async function EditClientPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!isUuid(id)) notFound();
  // Another user's client is a 404 from the API, which becomes the 404 page here (FR-02).
  const client = await loadFromApi<Client>("GET", "/v1/clients/{id}", { params: { id } });

  return (
    <section>
      <h1>{client.name}</h1>
      {client.archived_at && (
        <p className="notice">
          Archived on {dateFormat.format(new Date(client.archived_at))}. It is hidden from the
          client list and cannot get new invoices.
        </p>
      )}
      <ClientForm action={updateClient.bind(null, client.id)} client={client} submitLabel="Save" />
      {!client.archived_at && (
        <form action={archiveClient.bind(null, client.id)} className="danger-zone">
          <h2>Archive</h2>
          <p>Archiving hides the client from the list. Its invoices are kept.</p>
          <ArchiveButton name={client.name} />
        </form>
      )}
    </section>
  );
}
