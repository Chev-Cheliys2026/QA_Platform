import { OrganizationRegistrationPanel } from "@/components/organization-registration-panel";
import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";

export default async function OrganizationsPage() {
  const locale = await currentLocale();
  return (
    <main className="page">
      <h1 className="title">{translate(locale, "registration.title")}</h1>
      <OrganizationRegistrationPanel locale={locale} />
    </main>
  );
}
