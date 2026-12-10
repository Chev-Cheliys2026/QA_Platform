import { LabPanel } from "@/components/lab-panel";
import { PlatformPageHeader } from "@/components/platform-page-header";
import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";

export default async function OrdersPracticePage() {
  const locale = await currentLocale();
  const t = (key: Parameters<typeof translate>[1]) => translate(locale, key);
  const standUrl = new URL("/orders-practice", process.env.LAB_PUBLIC_LAUNCH_URL || "http://lab.localhost/launch");

  return (
    <main className="page booking-workspace orders-workspace">
      <PlatformPageHeader locale={locale} title={t("practice.orders.title")}
        description={t("ordersMission.intro")}
        parent={{ href: "/lab", label: "shell.practice" }} />
      <LabPanel locale={locale} ordersStandUrl={standUrl.href} />
    </main>
  );
}
