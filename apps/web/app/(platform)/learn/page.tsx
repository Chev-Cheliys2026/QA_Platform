import Link from "next/link";

import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";
import { learningTopics } from "@/lib/learning";

export default async function LearningPage() {
  const locale = await currentLocale();
  const t = (key: Parameters<typeof translate>[1]) => translate(locale, key);
  return (
    <main className="page wiki-page">
      <header className="wiki-hero">
      <h1 className="title">{t("learn.title")}</h1>
      <p className="lede">{t("learn.intro")}</p>
      <a href="#wiki-topics">{t("wiki.start")}</a>
      </header>
      <h2 id="wiki-topics">{t("learn.wiki")}</h2>
      <ol className="wiki-grid">
        {learningTopics.map((topic) => (
          <li key={topic}>
            <Link href={`/learn/wiki/${topic}`}>
              <strong>{t(`learn.${topic}.title`)}</strong>
              <span>{t(`wiki.${topic}.question`)}</span>
            </Link>
          </li>
        ))}
      </ol>
      <p><Link href="/learn/http-request">{t("httpLesson.title")}</Link></p>
      <p><Link href="/lab#lab-shop-lab">{t("learn.practice")}</Link></p>
    </main>
  );
}
