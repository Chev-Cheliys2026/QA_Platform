import { NotificationPreferencesPanel } from "@/components/notification-preferences-panel";
import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";

export default async function NotificationPreferencesPage() {
  const locale = await currentLocale();
  return (
    <main className="page auth-page">
      <h1 className="auth-title">{translate(locale, "notifications.title")}</h1>
      <p className="lede">{translate(locale, "notifications.description")}</p>
      <NotificationPreferencesPanel
        labels={{
          assessment_results: translate(locale, "notifications.assessment"),
          application_updates: translate(locale, "notifications.application"),
          contact_requests: translate(locale, "notifications.contact"),
          loading: translate(locale, "account.loading"),
          error: translate(locale, "account.error"),
          success: translate(locale, "account.success"),
          save: translate(locale, "profile.save"),
          retry: translate(locale, "assessment.retry"),
          signIn: translate(locale, "nav.login"),
          signInRequired: translate(locale, "notifications.signInRequired"),
          denied: translate(locale, "jobs.denied"),
          rateLimited: translate(locale, "notifications.rateLimited"),
        }}
      />
    </main>
  );
}
