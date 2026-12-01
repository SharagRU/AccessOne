import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "AccessOne — Voice-first Procurement Intelligence",
  description: "Voice-first procurement research assistant powered by Groq live web research",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-slate-950 text-slate-100 antialiased">{children}</body>
    </html>
  );
}
