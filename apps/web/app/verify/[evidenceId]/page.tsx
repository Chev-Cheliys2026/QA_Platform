import type { Metadata } from "next";

import { currentLocale } from "@/components/site-shell";
import { VerifyPanel } from "@/components/verify-panel";
import { translate } from "@/lib/i18n";

export const metadata: Metadata = {
  robots: { index: false, follow: false },
  referrer: "no-referrer",
};

export default async function VerifyPage({ params }: { params: Promise<{ evidenceId: string }> }) {
  const [locale, { evidenceId }] = await Promise.all([currentLocale(), params]);
  return (
    <main className="page">
      <h1 className="title">{translate(locale, "assessment.verify")}</h1>
      <VerifyPanel evidenceId={evidenceId} locale={locale} />
    </main>
  );
}
