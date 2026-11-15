import { AccountPanel } from "@/components/account-panel";
import { currentLocale } from "@/components/site-shell";
import { type MessageKey, translate } from "@/lib/i18n";

export async function AccountPage({ mode }: Readonly<{ mode: "security" | "consents" }>) {
  const locale = await currentLocale();
  const titleKey: MessageKey = mode === "security" ? "account.security.title" : "account.consents.title";
  return (
    <main className="page auth-page">
      <p className="eyebrow">{translate(locale, "account.eyebrow")}</p>
      <h1 className="auth-title">{translate(locale, titleKey)}</h1>
      <AccountPanel
        labels={{
          loading: translate(locale, "account.loading"),
          error: translate(locale, "account.error"),
          rotate: translate(locale, "account.rotate"),
          revoke: translate(locale, "account.revoke"),
          enroll: translate(locale, "account.enroll"),
          confirm: translate(locale, "account.confirm"),
          code: translate(locale, "account.code"),
          secret: translate(locale, "account.secret"),
          recovery: translate(locale, "account.recovery"),
          withdraw: translate(locale, "account.withdraw"),
          empty: translate(locale, "account.empty"),
          success: translate(locale, "account.success"),
        }}
        mode={mode}
      />
    </main>
  );
}
