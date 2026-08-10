import type { Metadata } from "next";
import "./globals.css";
import { Sidebar } from "@/components/sidebar";
import { TopBar } from "@/components/topbar";

export const metadata: Metadata = {
  title: "CRPS — Customer Revenue Protection System",
  description: "See which customers are likely to leave, why, and what to do about it.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="" />
        <link rel="stylesheet"
          href="https://fonts.googleapis.com/css2?family=Manrope:wght@600;700;800&family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@500;600&display=swap" />
      </head>
      <body>
        <Sidebar />
        <div className="lg:pl-[264px] min-h-screen flex flex-col">
          <TopBar />
          <main className="flex-1 w-full max-w-[1320px] px-6 lg:px-10 pt-9 pb-24">
            {children}
          </main>
        </div>
      </body>
    </html>
  );
}
