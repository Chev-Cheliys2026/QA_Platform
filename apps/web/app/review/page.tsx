import { ReviewPanel } from "@/components/review-panel";
import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";

export default async function ReviewPage() {
  const locale = await currentLocale();
  return (
    <main className="page">
      <h1 className="title">{translate(locale, "assessment.reviewQueue")}</h1>
      <ReviewPanel locale={locale} />
    </main>
  );
}
