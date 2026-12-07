import { PlatformPageHeader } from "@/components/platform-page-header";
import { LabPanel } from "@/components/lab-panel";
import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";

export default async function LabPage() {
  const locale = await currentLocale();
  return (
    <main className="page">
      <PlatformPageHeader locale={locale} title={translate(locale, "journey.catalogTitle")}
        description={translate(locale, "journey.catalogIntro")} />
      <LabPanel locale={locale} />
    </main>
  );
}
