import { notFound } from "next/navigation";

import { PlatformPageHeader } from "@/components/platform-page-header";
import { currentLocale } from "@/components/site-shell";
import { SandboxTrainer } from "@/components/sandbox-trainer";
import { translate } from "@/lib/i18n";

import "./trainer.css";

export default async function TrainerPage() {
  if (process.env.PX5_TRAINER_SANDBOX !== "true") notFound();
  const locale = await currentLocale();
  return (
    <main className="page wiki-page">
      <PlatformPageHeader locale={locale} title={translate(locale, "trainer.title")}
        description={translate(locale, "trainer.intro")}
        parent={{ href: "/learn/wiki/requirements", label: "learn.requirements.title" }} />
      <SandboxTrainer key={locale} locale={locale} />
    </main>
  );
}
