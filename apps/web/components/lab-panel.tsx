"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useState } from "react";

import { apiRequest } from "@/lib/api";
import { ShopLabBrief } from "@/components/shop-lab-brief";
import { ReportPanel } from "@/components/report-panel";
import { type Locale, translate } from "@/lib/i18n";

type Lab = {
  id: string;
  slug: string;
  title_key: string;
  version: string;
  build: string;
  is_training: boolean;
};
type Session = {
  id: string;
  state: string;
  seed: number;
  report_build: string;
  build: string;
  expires_at: string;
  reset_count: number;
  reset_limit: number;
  launch_action?: string;
  launch_token?: string;
};
type Reset = { reset_count: number; reset_limit: number };

function sessionRequestKey(): string {
  // The demo can run over HTTP, where randomUUID is unavailable.
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

export function LabPanel({ labels, locale }: Readonly<{ labels: Record<string, string>; locale: Locale }>) {
  const [session, setSession] = useState<Session>();
  const labs = useQuery({ queryKey: ["labs"], queryFn: () => apiRequest<Lab[]>("/labs") });
  const catalog = labs.data;
  useEffect(() => {
    const target = window.location.hash.slice(1);
    if (catalog?.some(({ slug }) => target === `lab-${slug}`)) {
      document.getElementById(target)?.scrollIntoView();
    }
  }, [catalog]);

  const start = useMutation({
    mutationFn: (id: string) =>
      apiRequest<Session>(`/labs/${id}/sessions`, {
        method: "POST",
        headers: { "Idempotency-Key": sessionRequestKey() },
      }),
    onSuccess: setSession,
  });
  const reset = useMutation({
    mutationFn: (id: string) =>
      apiRequest<Reset>(`/lab-sessions/${id}/reset`, { method: "POST" }),
    onSuccess: (value) =>
      setSession((current) => (current ? { ...current, ...value } : current)),
  });
  const finish = useMutation({
    mutationFn: (id: string) =>
      apiRequest<Session>(`/lab-sessions/${id}/finish`, { method: "POST" }),
    onSuccess: setSession,
  });
  if (labs.isPending) return <p role="status">{labels.loading}</p>;
  if (labs.isError) return <p role="alert">{labels.error}</p>;
  if (!labs.data?.length) return <p className="empty-state">{labels.empty}</p>;
  const canStart = !session || ["finished", "expired", "destroyed", "failed"].includes(session.state);
  const signInRequired = start.error?.message === "unauthenticated";
  return (
    <section className="lab-control">
      {labs.data.map((lab) => (
        <article className="lab-card lab-card-task" data-lab={lab.slug} id={`lab-${lab.slug}`} key={lab.id}>
          <div>
            <p className="eyebrow">{labels.training}</p>
            <h2>{lab.slug === "booking-lab" ? translate(locale, "practice.booking.title")
              : lab.slug === "orders-lab" ? translate(locale, "practice.orders.title")
              : labels.shopTitle}</h2>
            <p>{labels.version}: {lab.version} · {lab.build}</p>
          </div>
          {lab.slug === "shop-lab" && <ShopLabBrief locale={locale} />}
          {lab.slug === "booking-lab" && <p>{translate(locale, "practice.booking.brief")}</p>}
          {lab.slug === "orders-lab" && <p>{translate(locale, "practice.orders.brief")}</p>}
          <button data-testid="lab-start" disabled={start.isPending || !canStart} onClick={() => start.mutate(lab.id)} type="button">
            {start.isPending ? labels.starting : labels.start}
          </button>
        </article>
      ))}
      {session && (
        <div className="lab-session">
          <h2>{labels.session}</h2>
          <p>{labels.state}: {labels[session.state] ?? session.state}</p>
          <p>{labels.expires}: <time dateTime={session.expires_at}>{new Date(session.expires_at).toLocaleString()}</time></p>
          <p>{labels.resets}: {session.reset_count}/{session.reset_limit}</p>
          {session.launch_action && session.launch_token && (
            <form action={session.launch_action} method="post" target="_blank">
              <input name="launch_token" type="hidden" value={session.launch_token} />
              <button data-testid="lab-open" type="submit">{labels.open}</button>
            </form>
          )}
          <div className="lab-actions">
            <button disabled={reset.isPending || canStart} onClick={() => reset.mutate(session.id)} type="button">{labels.reset}</button>
            <button disabled={finish.isPending || canStart} onClick={() => finish.mutate(session.id)} type="button">{labels.finish}</button>
          </div>
        </div>
      )}
      <ReportPanel locale={locale} session={session} />
      {signInRequired && <div className="lab-actions">
        <p role="alert">{labels.signInRequired}</p>
        <Link href="/login">{labels.signIn}</Link>
        <Link href="/register">{labels.register}</Link>
      </div>}
      {((start.isError && !signInRequired) || reset.isError || finish.isError) && <p role="alert">{labels.error}</p>}
    </section>
  );
}
