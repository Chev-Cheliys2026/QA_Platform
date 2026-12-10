import Link from "next/link";

import { LearningRoute } from "@/components/learning-progress";
import { PlatformPageHeader } from "@/components/platform-page-header";
import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";
import { learningTopics } from "@/lib/learning";
import { hasStartedRequirements } from "@/lib/lesson-resume";

export default async function LearningPage() {
  const [locale, startedRequirements] = await Promise.all([currentLocale(), hasStartedRequirements()]);
  const t = (key: Parameters<typeof translate>[1]) => translate(locale, key);
  return (
    <main className="page wiki-page learning-index">
      <PlatformPageHeader locale={locale} title={t("learn.title")} />
      <LearningRoute locale={locale} startedRequirements={startedRequirements} />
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
