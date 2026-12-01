import { AuthPanel } from "@/components/auth-panel";
import { currentLocale } from "@/components/site-shell";
import { type MessageKey, translate } from "@/lib/i18n";

type Mode = "register" | "login" | "verify" | "reset" | "invitation";

const titles: Record<Mode, MessageKey> = {
  register: "auth.register.title",
  login: "auth.login.title",
  verify: "auth.verify.title",
  reset: "auth.reset.title",
  invitation: "auth.invitation.title",
};

export async function AuthPage({ mode }: Readonly<{ mode: Mode }>) {
  const locale = await currentLocale();
  return (
    <main className="page auth-page">
      <p className="eyebrow">{translate(locale, "auth.eyebrow")}</p>
      <h1 className="auth-title">{translate(locale, titles[mode])}</h1>
      <p className="lede">{translate(locale, "auth.body")}</p>
      <AuthPanel
        labels={{
          email: translate(locale, "auth.email"),
          password: translate(locale, "auth.password"),
          newPassword: translate(locale, "auth.newPassword"),
          submit: translate(locale, `auth.${mode}.submit` as MessageKey),
          pending: translate(locale, "auth.pending"),
          success: translate(locale, `auth.${mode}.success` as MessageKey),
          error: translate(locale, "auth.error"),
          consent: translate(locale, "auth.consent"),
          dashboard: translate(locale, "nav.dashboard"),
          missingToken: translate(locale, "auth.missingToken"),
        }}
        locale={locale}
        mode={mode}
      />
    </main>
  );
}
