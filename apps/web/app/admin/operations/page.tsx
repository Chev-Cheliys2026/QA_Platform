import { StaffOperationsPanel } from "@/components/staff-operations-panel";
import { translate } from "@/lib/i18n";
import { currentLocale } from "@/components/site-shell";

export default async function StaffOperationsPage() {
  const locale = await currentLocale();
  return (
    <main className="page">
      <h1 className="title">{translate(locale, "staff.title")}</h1>
      <StaffOperationsPanel locale={locale} />
    </main>
  );
}
