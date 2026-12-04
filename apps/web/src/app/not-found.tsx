import Link from "next/link";

export default function NotFound() {
  return (
    <main className="narrow">
      <h1>Not found</h1>
      <p>This page does not exist, or it belongs to another account.</p>
      <p>
        <Link href="/clients">Back to clients</Link>
      </p>
    </main>
  );
}
