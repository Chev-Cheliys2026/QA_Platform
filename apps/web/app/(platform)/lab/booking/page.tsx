import { PlatformPageHeader } from "@/components/platform-page-header";

import { LabPanel } from "@/components/lab-panel";
import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";

export default async function BookingPracticePage() {
  const locale = await currentLocale();
  const t = (key: Parameters<typeof translate>[1]) => translate(locale, key);
  return (
    <main className="page booking-workspace">
      <PlatformPageHeader locale={locale} title={t("practice.booking.title")}
        description={`${t("journey.booking")} · ${t("passport.beginner")}`}
        parent={{ href: "/lab", label: "shell.practice" }} />
      <LabPanel locale={locale} bookingWorkspace />
    </main>
  );
}
