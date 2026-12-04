import Link from "next/link";

import { HttpRequestLesson } from "@/components/http-request-lesson";
import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";

export default async function HttpRequestPage() {
  const locale = await currentLocale();
  return (
    <main className="page">
      <h1 className="title">{translate(locale, "httpLesson.title")}</h1>
      <p className="lede">{translate(locale, "httpLesson.intro")}</p>
      <HttpRequestLesson locale={locale} />
      <p><Link href="/learn">{translate(locale, "learn.return")}</Link></p>
    </main>
  );
}
