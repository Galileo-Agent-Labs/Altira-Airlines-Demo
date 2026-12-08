import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "My trips | Altira Air",
  description: "Altira Air: manage your trips",
  robots: { index: false, follow: false },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="font-sans">{children}</body>
    </html>
  );
}
