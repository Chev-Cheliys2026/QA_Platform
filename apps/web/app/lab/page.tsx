import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";

export default async function LabPage() {
  const locale = await currentLocale();
  return (
    <main className="page">
      <p className="eyebrow">{translate(locale, "lab.eyebrow")}</p>
      <h1 className="title">{translate(locale, "lab.title")}</h1>
      <p className="lede">{translate(locale, "lab.body")}</p>
      <p className="empty-state" role="status">
        {translate(locale, "lab.status")}
      </p>
    </main>
  );
}
