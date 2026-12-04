"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { type FormEvent, useState, useSyncExternalStore } from "react";

import { apiRequest, fragmentToken } from "@/lib/api";
import type { Locale } from "@/lib/i18n";

type Mode = "register" | "resend" | "login" | "verify" | "reset" | "invitation";
type Labels = {
  email: string;
  password: string;
  newPassword: string;
  submit: string;
  pending: string;
  success: string;
  error: string;
  consent: string;
  missingToken: string;
  secondFactor: string;
  login: string;
  reset: string;
  resend: string;
  invalidToken: string;
  passwordChanged: string;
};
type AuthResult = { status?: string; challenge_token?: string };
type LegalDocument = { id: string; content_template: string };

function subscribeToHashChange(onChange: () => void): () => void {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}

export function AuthPanel({
  mode,
  locale,
  labels,
}: Readonly<{ mode: Mode; locale: Locale; labels: Labels }>) {
  const [challenge, setChallenge] = useState<string>();
  const token = useSyncExternalStore(
    subscribeToHashChange,
    () => fragmentToken(window.location.hash),
    () => undefined,
  );
  const legal = useQuery({
    queryKey: ["legal-documents", locale],
    queryFn: () => apiRequest<LegalDocument[]>(`/legal/documents?locale=${locale}`),
    enabled: mode === "register",
  });
  const mutation = useMutation({
    onSuccess: (result) => {
      if (mode !== "login") return;
      if (result?.status === "authenticated") window.location.replace("/dashboard");
      else if (result?.status === "second_factor_required") setChallenge(result.challenge_token);
    },
    mutationFn: (payload: Record<string, unknown>) => {
      const routes: Record<Mode, string> = {
        register: "/auth/register",
        resend: "/auth/verify-email/resend",
        login: challenge ? "/auth/2fa/confirm" : "/auth/login",
        verify: "/auth/verify-email",
        reset: token ? "/auth/password/confirm" : "/auth/password/reset",
        invitation: "/org-invitations/accept",
      };
      return apiRequest<AuthResult>(routes[mode], { method: "POST", body: JSON.stringify(payload) });
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    if (mode === "register") {
      mutation.mutate({
        email: data.get("email"),
        password: data.get("password"),
        locale,
        consent_document_ids: legal.data?.map((item) => item.id) ?? [],
      });
    } else if (mode === "login") {
      mutation.mutate(challenge
        ? { challenge_token: challenge, code: data.get("code") }
        : { email: data.get("email"), password: data.get("password") });
    } else if ((mode === "reset" && !token) || mode === "resend") {
      mutation.mutate({ email: data.get("email") });
    } else if (mode === "reset") {
      mutation.mutate({ token, new_password: data.get("newPassword") });
    } else {
      mutation.mutate({ token });
    }
  }

  const needsToken = mode === "verify" || mode === "invitation";
  return (
    <form className="auth-form" onSubmit={submit}>
      {(mode === "register" || (mode === "login" && !challenge) || (mode === "reset" && !token) || mode === "resend") && (
        <label>
          <span>{labels.email}</span>
          <input autoComplete="email" name="email" required type="email" />
        </label>
      )}
      {(mode === "register" || (mode === "login" && !challenge)) && (
        <label>
          <span>{labels.password}</span>
          <input
            autoComplete={mode === "register" ? "new-password" : "current-password"}
            minLength={12}
            name="password"
            required
            type="password"
          />
        </label>
      )}
      {mode === "login" && challenge && (
        <label>{labels.secondFactor}
          <input name="code" autoComplete="one-time-code" minLength={6} maxLength={32} required />
        </label>
      )}
      {mode === "reset" && token && (
        <label>
          <span>{labels.newPassword}</span>
          <input autoComplete="new-password" minLength={12} name="newPassword" required type="password" />
        </label>
      )}
      {mode === "register" && (
        <label className="consent-check">
          <input disabled={!legal.data?.length} required type="checkbox" />
          <span>{labels.consent}</span>
        </label>
      )}
      {needsToken && !token ? (
        <p role="alert">{labels.missingToken}</p>
      ) : (
        <button disabled={mutation.isPending || (mode === "register" && !legal.data?.length)} type="submit">
          {mutation.isPending ? labels.pending : labels.submit}
        </button>
      )}
      {mode !== "login" && mutation.isSuccess && <p role="status">
        {mutation.data?.status === "password_changed" ? labels.passwordChanged : labels.success}
      </p>}
      {mutation.isError && <p role="alert">
        {mutation.error.message === "invalid_token" ? labels.invalidToken : labels.error}
      </p>}
      {mode === "login" && !challenge && <Link href="/reset-password">{labels.reset}</Link>}
      {(mode === "register" || mode === "verify" || mode === "login") &&
        !challenge && <Link href="/resend-verification">{labels.resend}</Link>}
      {(mode === "resend" || (mode === "verify" && mutation.isSuccess) ||
        mutation.data?.status === "password_changed") && <Link href="/login">{labels.login}</Link>}
      {mode === "reset" && token && mutation.error?.message === "invalid_token" &&
        <Link href="/reset-password">{labels.reset}</Link>}
    </form>
  );
}
