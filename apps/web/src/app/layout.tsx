import type { Metadata } from "next";
import type { ReactNode } from "react";

import "./globals.css";

export const metadata: Metadata = {
  title: { default: "PayNudge", template: "%s · PayNudge" },
  description: "Invoices and automatic payment reminders",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        {children}
        <footer className="footer">PayNudge · University DevOps project, December 2026</footer>
      </body>
    </html>
  );
}
