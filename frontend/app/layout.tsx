import type { Metadata } from "next";

import { SiteHeader } from "@/components/site-header";
import { API_BASE_URL } from "@/lib/api";
import { THEME_SCRIPT } from "@/lib/theme";

// All here, in this order, so no page looks different depending on where you came from.
import "./globals.css";
import "./simulate.css";
import "./results.css";
import "./map.css";

export const metadata: Metadata = {
  title: "ModelCouncil",
  description: "Simulated people hear about your product, talk it over and decide whether to buy",
};

const API_DOCS = new URL("/docs", API_BASE_URL).toString();

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    // The script below sets the theme before React runs, so the attribute may differ.
    <html lang="en" data-scroll-behavior="smooth" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body>
        <SiteHeader />
        <main>{children}</main>
        <footer className="siteFooter">
          <p>The people are simulated. Check with real customers before you spend money.</p>
          <a href={API_DOCS} target="_blank" rel="noreferrer">API documentation</a>
        </footer>
      </body>
    </html>
  );
}
