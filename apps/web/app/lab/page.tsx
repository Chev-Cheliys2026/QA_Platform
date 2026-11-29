import { LabPanel } from "@/components/lab-panel";
import { currentLocale } from "@/components/site-shell";
import { type MessageKey, translate } from "@/lib/i18n";

const keys = ["loading", "error", "empty", "training", "shopTitle", "version", "start", "starting", "session", "state", "expires", "resets", "open", "reset", "finish", "provisioning", "running", "paused", "finished", "expired", "destroyed", "failed", "signInRequired", "signIn", "register"] as const;

export default async function LabPage() {
  const locale = await currentLocale();
  return (
    <main className="page">
      <p className="eyebrow">{translate(locale, "lab.eyebrow")}</p>
      <h1 className="title">{translate(locale, "lab.title")}</h1>
      <p className="lede">{translate(locale, "lab.body")}</p>
      <LabPanel locale={locale} labels={Object.fromEntries(keys.map((key) => [key, translate(locale, `lab.${key}` as MessageKey)]))} />
    </main>
  );
}
