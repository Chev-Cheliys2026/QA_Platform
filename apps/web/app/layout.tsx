import type { Metadata } from "next";
import type { ReactNode } from "react";

import { currentLocale, SiteHeader } from "@/components/site-shell";
import { QueryProvider } from "@/components/query-provider";
import { translate } from "@/lib/i18n";

import "./globals.css";

export async function generateMetadata(): Promise<Metadata> {
  const locale = await currentLocale();
  return {
    title: translate(locale, "brand.name"),
    description: translate(locale, "home.body"),
  };
}

export default async function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  const locale = await currentLocale();
  return (
    <html lang={locale}>
      <body>
        <QueryProvider>
          <SiteHeader />
          <div id="main-content" tabIndex={-1}>{children}</div>
        </QueryProvider>
      </body>
    </html>
  );
}
