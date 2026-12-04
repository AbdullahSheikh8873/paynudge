/** A client as `GET /v1/clients` returns it. */
export type Client = {
  id: string;
  name: string;
  email: string;
  company: string | null;
  archived_at: string | null;
  created_at: string;
};
