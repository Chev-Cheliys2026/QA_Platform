import { cookies } from "next/headers";

import { AuthPanel } from "@/components/auth-panel";
import { currentLocale } from "@/components/site-shell";
import { bookingDemoCompleted, bookingDemoCookie } from "@/lib/booking-demo";
import { type MessageKey, translate } from "@/lib/i18n";

type Mode = "register" | "resend" | "login" | "verify" | "reset" | "invitation";

const titles: Record<Mode, MessageKey> = {
  resend: "auth.resend.title",
  register: "auth.register.title",
  login: "auth.login.title",
  verify: "auth.verify.title",
  reset: "auth.reset.title",
  invitation: "auth.invitation.title",
};

const demoDescriptions: Partial<Record<Mode, MessageKey>> = {
  register: "home.booking.registerBody",
  verify: "home.booking.verifyBody",
  login: "home.booking.loginBody",
};

export async function AuthPage({ mode }: Readonly<{ mode: Mode }>) {
  const locale = await currentLocale();
  const fromDemo = (await cookies()).get(bookingDemoCookie)?.value === bookingDemoCompleted;
  const description = (fromDemo ? demoDescriptions[mode] : undefined) ?? "auth.body";
  return (
    <main className="page auth-page">
      <p className="eyebrow">{translate(locale, "auth.eyebrow")}</p>
      <h1 className="auth-title">{translate(locale, titles[mode])}</h1>
      <p className="lede" id="auth-intro">{translate(locale, description)}</p>
      <AuthPanel
        labels={{
          login: translate(locale, "nav.login"),
          reset: translate(locale, "auth.reset.title"),
          resend: translate(locale, "auth.resend.title"),
          invalidToken: translate(locale, "auth.invalidToken"),
          passwordChanged: translate(locale, "auth.passwordChanged"),
          email: translate(locale, "auth.email"),
          password: translate(locale, "auth.password"),
          newPassword: translate(locale, "auth.newPassword"),
          submit: translate(locale, `auth.${mode}.submit` as MessageKey),
          pending: translate(locale, "auth.pending"),
          success: translate(locale, `auth.${mode}.success` as MessageKey),
          error: translate(locale, "auth.error"),
          consent: translate(locale, "auth.consent"),
          secondFactor: translate(locale, "journey.secondFactor"),
          missingToken: translate(locale, "auth.missingToken"),
        }}
        locale={locale}
        mode={mode}
      />
    </main>
  );
}
