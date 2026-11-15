import Link from "next/link";

import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";

export default async function HomePage() {
  const locale = await currentLocale();
  return (
    <main className="page">
      <p className="eyebrow">{translate(locale, "home.eyebrow")}</p>
      <h1 className="title">{translate(locale, "home.title")}</h1>
      <p className="lede">{translate(locale, "home.body")}</p>
      <Link className="primary-link" href="/lab">
        {translate(locale, "home.cta")}
      </Link>
      <section className="foundation-row">
        <h2>{translate(locale, "home.foundation")}</h2>
        <p>{translate(locale, "home.foundationBody")}</p>
      </section>
    </main>
  );
}
