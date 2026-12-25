import Link from "next/link";
import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import Header from "@/components/Header";
import { THEME_SCRIPT } from "@/components/ThemeToggle";
import UpdateBanner from "@/components/UpdateBanner";

import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "ClearPath — customs and import assistant",
  description:
    "HS codes, duty and tax estimates, permit checklists and shipment tracking for imports into Ethiopia and other countries",
  applicationName: "ClearPath",
  appleWebApp: { capable: true, title: "ClearPath", statusBarStyle: "default" },
  formatDetection: { telephone: false },
};

export const viewport: Viewport = {
  themeColor: "#047857",
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
      suppressHydrationWarning
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className="flex min-h-full flex-col font-sans">
        <Header />
        <UpdateBanner />
        <main className="flex flex-1 flex-col">{children}</main>
        <footer className="border-t border-slate-200 bg-white">
          <div className="mx-auto flex max-w-7xl flex-col gap-2 px-4 py-4 text-xs text-slate-500 sm:flex-row sm:items-start sm:justify-between sm:px-6">
            <p>
              Ethiopia: tariff, exchange rates and forms from the Ethiopian Electronic Single Window. Other countries:
              duty rates from World Bank WITS. Estimates only: customs makes the final assessment.
            </p>
            <nav className="flex shrink-0 gap-4">
              <Link href="/privacy" className="hover:text-slate-900 hover:underline">
                Privacy
              </Link>
              <Link href="/terms" className="hover:text-slate-900 hover:underline">
                Terms
              </Link>
            </nav>
          </div>
        </footer>
      </body>
    </html>
  );
}
