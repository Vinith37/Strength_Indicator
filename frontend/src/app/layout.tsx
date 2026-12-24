import type { Metadata } from "next";
import "./globals.css";
import { ToastProvider } from "@/components/common/ToastProvider";
import { TopNav } from "@/components/common/TopNav";

export const metadata: Metadata = {
  title: "NSE Pulse — Equity & F&O Analytics Platform",
  description: "TradingView-style Equity Dashboard and Live Option Chain & Strategy Builder powered by NseKit-MCP",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-[#0b0e14] text-[#e6edf7] antialiased">
        <ToastProvider>
          <TopNav />
          <main className="min-h-[calc(100vh-3rem)]">{children}</main>
        </ToastProvider>
      </body>
    </html>
  );
}
