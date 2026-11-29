import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { currentLocale } from "@/components/site-shell";
import { VerifyPanel, type Verification } from "@/components/verify-panel";
import { translate } from "@/lib/i18n";

const API_TARGET = process.env.API_INTERNAL_BASE_URL ?? "http://localhost:8000/api/v1";

export const metadata: Metadata = {
  robots: { index: false, follow: false },
  referrer: "no-referrer",
};

export default async function VerifyPage({ params }: { params: Promise<{ evidenceId: string }> }) {
  const [locale, { evidenceId }] = await Promise.all([currentLocale(), params]);
  const response = await fetch(
    `${API_TARGET}/verify/${encodeURIComponent(evidenceId)}?locale=${locale}`,
    { cache: "no-store" },
  ).catch(() => undefined);
  if (response?.status === 404) notFound();
  const initialRecord = response?.ok ? (await response.json()) as Verification : undefined;
  return (
    <main className="page">
      <h1 className="title">{translate(locale, "assessment.verify")}</h1>
      <VerifyPanel evidenceId={evidenceId} locale={locale} initialRecord={initialRecord} />
    </main>
  );
}
