import type { Metadata } from "next";
import Link from "next/link";

import { loadFromApi } from "@/lib/api";

import type { Client } from "./types";

export const metadata: Metadata = { title: "Clients" };

type SearchParams = Promise<{ archived?: string }>;

const dateFormat = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeZone: "UTC" });

export default async function ClientsPage({ searchParams }: { searchParams: SearchParams }) {
  const showArchived = (await searchParams).archived === "1";
  const clients = await loadFromApi<Client[]>("GET", "/v1/clients", {
    query: showArchived ? { include_archived: "true" } : {},
  });

  return (
    <section>
      <div className="heading-row">
        <h1>Clients</h1>
        <Link href="/clients/new" className="button">
          New client
        </Link>
      </div>
      <p>
        {showArchived ? (
          <Link href="/clients">Hide archived clients</Link>
        ) : (
          <Link href="/clients?archived=1">Show archived clients</Link>
        )}
      </p>
      {clients.length === 0 ? (
        <p className="empty">No clients yet. Add your first client to start invoicing.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th scope="col">Name</th>
              <th scope="col">Email</th>
              <th scope="col">Company</th>
              <th scope="col">Status</th>
            </tr>
          </thead>
          <tbody>
            {clients.map((client) => (
              <tr key={client.id}>
                <td>
                  <Link href={`/clients/${client.id}`}>{client.name}</Link>
                </td>
                <td>{client.email}</td>
                <td>{client.company ?? "—"}</td>
                <td>
                  {client.archived_at
                    ? `Archived ${dateFormat.format(new Date(client.archived_at))}`
                    : "Active"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
