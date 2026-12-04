import { LabPanel } from "@/components/lab-panel";
import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";

export default async function LabPage() {
  const locale = await currentLocale();
  return (
    <main className="page">
      <p className="eyebrow">{translate(locale, "lab.eyebrow")}</p>
      <h1 className="title">{translate(locale, "journey.catalogTitle")}</h1>
      <p className="lede">{translate(locale, "journey.catalogIntro")}</p>
      <LabPanel locale={locale} />
    </main>
  );
}
