import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";

export default async function PassportPage() {
  const locale = await currentLocale();
  return (
    <main className="page">
      <p className="eyebrow">{translate(locale, "passport.eyebrow")}</p>
      <h1 className="title">{translate(locale, "passport.title")}</h1>
      <p className="lede">{translate(locale, "passport.body")}</p>
      <p className="empty-state" role="status">
        {translate(locale, "passport.empty")}
      </p>
    </main>
  );
}
