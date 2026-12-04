import Link from "next/link";
import { redirect, notFound } from "next/navigation";
import { currentSession } from "@/lib/server-session";

import { ReviewPanel } from "@/components/review-panel";
import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";

export default async function ReviewPage() {
  const session = await currentSession();
  if (!session) redirect("/login");
  if (!session.is_staff && !session.is_reviewer) notFound();
  const locale = await currentLocale();
  return (
    <main className="page">
      <h1 className="title">{translate(locale, "assessment.reviewQueue")}</h1>
      {session.is_staff && <>
      <p><Link href="/admin/organizations">{translate(locale, "organizations.title")}</Link></p>
      <p><Link href="/admin/jobs">{translate(locale, "jobs.moderate")}</Link></p>
      <p><Link href="/admin/operations">{translate(locale, "staff.title")}</Link></p>
      </>}
      <ReviewPanel locale={locale} />
    </main>
  );
}
