import Link from "next/link";

import { LabPanel } from "@/components/lab-panel";
import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";

export default async function BookingPracticePage() {
  const locale = await currentLocale();
  const t = (key: Parameters<typeof translate>[1]) => translate(locale, key);
  return (
    <main className="page booking-workspace">
      <header>
        <Link href="/lab">{t("journey.catalogTitle")}</Link>
        <h1 className="title">{t("practice.booking.title")}</h1>
        <p className="lede">{t("journey.booking")} · {t("passport.beginner")}</p>
      </header>
      <LabPanel locale={locale} bookingWorkspace />
    </main>
  );
}
