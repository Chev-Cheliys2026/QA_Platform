import Link from "next/link";

import { PlatformPageHeader } from "@/components/platform-page-header";
import { HttpRequestLesson } from "@/components/http-request-lesson";
import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";

export default async function HttpRequestPage() {
  const locale = await currentLocale();
  return (
    <main className="page">
      <PlatformPageHeader locale={locale} title={translate(locale, "httpLesson.title")}
        description={translate(locale, "httpLesson.intro")} parent={{ href: "/learn", label: "shell.learn" }} />
      <HttpRequestLesson locale={locale} />
      <p><Link href="/learn">{translate(locale, "learn.return")}</Link></p>
    </main>
  );
}
