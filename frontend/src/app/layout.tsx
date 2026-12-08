import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Chela — AI Scheduling Assistant",
  description:
    "AI scheduling assistant powered by Gemini, Google Calendar, preference memory, and MCP.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-zinc-950 text-zinc-100 antialiased">
        {children}
      </body>
    </html>
  );
}