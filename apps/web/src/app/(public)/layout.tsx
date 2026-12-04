import type { ReactNode } from "react";

export default function PublicLayout({ children }: { children: ReactNode }) {
  return (
    <main className="narrow">
      <p className="brand">PayNudge</p>
      {children}
    </main>
  );
}
