import Link from "next/link";
import { notFound } from "next/navigation";

import { WikiExercise } from "@/components/wiki-exercise";
import { CompleteLesson } from "@/components/learning-progress";
import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";
import { learningTopics } from "@/lib/learning";

export default async function ReferenceArticle({ params }: { params: Promise<{ topic: string }> }) {
  const { topic } = await params;
  const current = learningTopics.find((item) => item === topic);
  if (!current) notFound();
  const next = learningTopics[learningTopics.indexOf(current) + 1];
  const locale = await currentLocale();
  const t = (key: Parameters<typeof translate>[1]) => translate(locale, key);
  return (
    <main className="page wiki-page">
      <p className="eyebrow">{t("learn.wiki")}</p>
      <h1 className="title">{t(`learn.${current}.title`)}</h1>
      <p className="lede">{t(`learn.${current}.body`)}</p>
      <WikiExercise key={current} locale={locale} topic={current} />
      <CompleteLesson locale={locale} lesson={current} />
      {current === "requirements" && <>
        <p>{t("firstPractice.wikiTransfer")}</p>
        <ul>
          <li><Link href="/lab#lab-booking-lab">{t("practice.booking.title")}</Link></li>
          <li><Link href="/lab#lab-booking-refunds-lab">{t("practice.refunds.title")}</Link></li>
        </ul>
      </>}
      <p>{next ? (
        <Link href={`/learn/wiki/${next}`}>{t(`learn.${next}.title`)}</Link>
      ) : (
        <Link href="/lab#lab-shop-lab">{t("learn.practice")}</Link>
      )}</p>
      <p><Link href="/learn">{t("learn.return")}</Link></p>
    </main>
  );
}
