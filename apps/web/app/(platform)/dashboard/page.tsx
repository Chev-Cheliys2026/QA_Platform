import Link from "next/link";

import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";

export default async function DashboardPage() {
  const locale = await currentLocale();
  return (
    <main className="page">
      <h1 className="title">{translate(locale, "nav.dashboard")}</h1>
      <p className="lede">{translate(locale, "dashboard.body")}</p>
      <p><Link href="/learn">{translate(locale, "learn.title")}</Link></p>
      <Link href="/lab">{translate(locale, "nav.lab")}</Link>
    </main>
  );
}
