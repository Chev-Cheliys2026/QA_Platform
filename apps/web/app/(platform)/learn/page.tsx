import Link from "next/link";

import { PlatformPageHeader } from "@/components/platform-page-header";
import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";
import { learningTopics } from "@/lib/learning";

export default async function LearningPage() {
  const locale = await currentLocale();
  const t = (key: Parameters<typeof translate>[1]) => translate(locale, key);
  return (
    <main className="page wiki-page">
      <PlatformPageHeader locale={locale} title={t("learn.title")} description={t("learn.intro")}>
        <a href="#wiki-topics">{t("wiki.start")}</a>
      </PlatformPageHeader>
      <h2 id="wiki-topics">{t("learn.wiki")}</h2>
      <ol className="wiki-grid">
        {learningTopics.map((topic) => (
          <li key={topic}>
            <Link href={`/learn/wiki/${topic}`}>
              <strong>{t(`learn.${topic}.title`)}</strong>
              <span>{t(topic === "requirements" ? "requirements.outcome" : `wiki.${topic}.question`)}</span>
            </Link>
          </li>
        ))}
      </ol>
      <p><Link href="/learn/http-request">{t("httpLesson.title")}</Link></p>
      <p><Link href="/lab#lab-shop-lab">{t("learn.practice")}</Link></p>
    </main>
  );
}
