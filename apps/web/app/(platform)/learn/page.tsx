import Link from "next/link";

import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";
import { learningTopics } from "@/lib/learning";

export default async function LearningPage() {
  const locale = await currentLocale();
  const t = (key: Parameters<typeof translate>[1]) => translate(locale, key);
  return (
    <main className="page">
      <h1 className="title">{t("learn.title")}</h1>
      <p className="lede">{t("learn.intro")}</p>
      <ol>
        {learningTopics.map((topic) => (
          <li key={topic}>
            <Link href={`/learn/wiki/${topic}`}>{t(`learn.${topic}.title`)}</Link>
          </li>
        ))}
      </ol>
      <p><Link href="/learn/http-request">{t("httpLesson.title")}</Link></p>
      <p><Link href="/lab">{t("learn.practice")}</Link></p>
    </main>
  );
}
