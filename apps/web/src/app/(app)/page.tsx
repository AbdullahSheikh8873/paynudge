import { redirect } from "next/navigation";

// The dashboard (US-08) arrives in PR 8; until then the home page is the client list.
export default function Home() {
  redirect("/clients");
}
