import Link from "next/link";
import { notFound } from "next/navigation";

import { PlatformPageHeader } from "@/components/platform-page-header";
import { rememberRequirementsVisit, submitRequirementsStep } from "./actions";
import { RequirementsModule } from "@/components/requirements-module";
import { WikiExercise } from "@/components/wiki-exercise";
import { CompleteLesson } from "@/components/learning-progress";
import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";
import { learningTopics } from "@/lib/learning";
import { requirementsCheckpoint } from "@/lib/lesson-resume";

import "./requirements.css";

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
      {current === "requirements" ? (
        <RequirementsModule key={locale} locale={locale} initial={await requirementsCheckpoint()}
          rememberAction={rememberRequirementsVisit} submitAction={submitRequirementsStep} />
      ) : (
        <>
          <WikiExercise key={current} locale={locale} topic={current} />
          <CompleteLesson locale={locale} lesson={current} />
        </>
      )}
      {current === "requirements" && process.env.PX5_TRAINER_SANDBOX === "true" && (
        <p><Link href="/learn/wiki/requirements/trainer">{t("trainer.title")}</Link></p>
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
