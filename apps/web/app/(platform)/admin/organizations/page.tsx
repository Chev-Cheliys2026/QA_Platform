import { OrganizationVerificationPanel } from "@/components/organization-verification-panel";
import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";

export default async function OrganizationsPage() {
  const locale = await currentLocale();
  return (
    <main className="page">
      <h1 className="title">{translate(locale, "organizations.title")}</h1>
      <OrganizationVerificationPanel locale={locale} />
    </main>
  );
}
