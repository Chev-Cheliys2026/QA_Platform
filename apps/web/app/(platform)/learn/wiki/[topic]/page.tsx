import Link from "next/link";
import { notFound } from "next/navigation";

import { PlatformPageHeader } from "@/components/platform-page-header";
import { rememberRequirementsVisit } from "./actions";
import { WikiExercise } from "@/components/wiki-exercise";
import { CompleteLesson } from "@/components/learning-progress";
import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";
import { bookingPracticePath, learningTopics } from "@/lib/learning";

export default async function ReferenceArticle({ params }: { params: Promise<{ topic: string }> }) {
  const { topic } = await params;
  const current = learningTopics.find((item) => item === topic);
  if (!current) notFound();
  const next = learningTopics[learningTopics.indexOf(current) + 1];
  const locale = await currentLocale();
  const t = (key: Parameters<typeof translate>[1]) => translate(locale, key);
  return (
    <main className="page wiki-page">
      <PlatformPageHeader locale={locale} title={t(`learn.${current}.title`)}
        description={t(`learn.${current}.body`)} parent={{ href: "/learn", label: "shell.learn" }} />
      <WikiExercise key={current} locale={locale} topic={current} />
      <CompleteLesson locale={locale} lesson={current}
        onStart={current === "requirements" ? rememberRequirementsVisit : undefined} />
      {current === "requirements" && (
        <section className="verification-path" aria-labelledby="wiki-practice">
          <h2 id="wiki-practice">{t("practice.booking.title")}</h2>
          <p>{t("firstPractice.wikiTransfer")}</p>
          <Link className="journey-primary" href={bookingPracticePath}>{t("firstPractice.practice.action")}</Link>
          <p><Link href="/lab#lab-booking-refunds-lab">{t("practice.refunds.title")}</Link></p>
        </section>
      )}
      <p>{next ? (
        <Link href={`/learn/wiki/${next}`}>{t(`learn.${next}.title`)}</Link>
      ) : (
        <Link href="/lab#lab-shop-lab">{t("learn.practice")}</Link>
      )}</p>
      <p><Link href="/learn">{t("learn.return")}</Link></p>
    </main>
  );
}
