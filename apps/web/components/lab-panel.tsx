"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { apiRequest } from "@/lib/api";
import { ShopLabBrief } from "@/components/shop-lab-brief";
import { ReportPanel, SubmissionAvailabilityNotice, useReportSubmissions } from "@/components/report-panel";
import { type Locale, type MessageKey, translate } from "@/lib/i18n";
import { type LabCatalogEntry, labCatalogKey } from "@/lib/lab-unlocks";
import { LabUnlockRequirements } from "@/components/lab-unlock-requirements";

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

const labCards: Record<string, { skill: MessageKey; title?: MessageKey; brief?: MessageKey; tone: string }> = {
  "shop-lab": { skill: "journey.shop", tone: "shop" },
  "booking-lab": { skill: "journey.booking", title: "practice.booking.title", brief: "practice.booking.brief", tone: "booking" },
  "booking-refunds-lab": { skill: "journey.booking", title: "practice.refunds.title", tone: "booking" },
  "orders-lab": { skill: "journey.orders", title: "practice.orders.title", brief: "practice.orders.brief", tone: "orders" },
};
const activeKey = ["active-lab-sessions"];

export function LabPanel({ labels, locale }: Readonly<{ labels: Record<string, string>; locale: Locale }>) {
  const [selected, setSelected] = useState<Session>();
  const sessionArea = useRef<HTMLElement>(null);
  const query = useQueryClient();
  const labs = useQuery({ queryKey: labCatalogKey, queryFn: () => apiRequest<LabCatalogEntry[]>("/labs") });
  const taxonomy = useQuery({
    queryKey: ["jobs-taxonomy", locale],
    queryFn: () => apiRequest<{ skills: { slug: string; name: string }[] }>(`/skills?locale=${locale}`),
    enabled: Boolean(labs.data?.some((lab) => lab.locked && lab.unlock_rule?.skill_slug)),
  });
  const active = useQuery({
    queryKey: activeKey,
    queryFn: () => apiRequest<Session[]>("/me/lab-sessions/active"),
    retry: false,
    refetchInterval: 5000,
  });
  const reports = useReportSubmissions();
  const catalog = labs.data;
  const current = active.data?.find((item) => item.id === selected?.id) ?? active.data?.[0];
  const session = current && selected?.id === current.id ? { ...selected, ...current } : current;
  const selectedId = selected?.id;

  useEffect(() => {
    const target = window.location.hash.slice(1);
    if (catalog && (target === "submissions-heading" || catalog.some(({ slug }) => target === `lab-${slug}`))) {
      document.getElementById(target)?.scrollIntoView();
    }
  }, [catalog]);

  useEffect(() => {
    if (selectedId) {
      sessionArea.current?.scrollIntoView({ block: "nearest" });
      sessionArea.current?.focus({ preventScroll: true });
    }
  }, [selectedId]);

  const start = useMutation({
    mutationFn: (id: string) =>
      apiRequest<Session>(`/labs/${id}/sessions`, {
        method: "POST",
        headers: { "Idempotency-Key": sessionRequestKey() },
      }),
    onSuccess: (value) => {
      setSelected(value);
      query.setQueryData<Session[]>(activeKey, (items) => [value, ...(items ?? []).filter(({ id }) => id !== value.id)]);
      void query.invalidateQueries({ queryKey: activeKey });
    },
    onError: (error) => {
      void query.invalidateQueries({ queryKey: activeKey });
      if (error.message === "lab_locked") void query.invalidateQueries({ queryKey: labCatalogKey });
    },
  });
  const reset = useMutation({
    mutationFn: (id: string) => apiRequest<Reset>(`/lab-sessions/${id}/reset`, { method: "POST" }),
    onSuccess: () => query.invalidateQueries({ queryKey: activeKey }),
  });
  const finish = useMutation({
    mutationFn: (id: string) => apiRequest<Session>(`/lab-sessions/${id}/finish`, { method: "POST" }),
    onSuccess: (value) => {
      query.setQueryData<Session[]>(activeKey, (items) => items?.filter(({ id }) => id !== value.id));
      setSelected(value);
      return query.invalidateQueries({ queryKey: activeKey });
    },
  });
  if (labs.isPending || active.isPending) return <p role="status">{labels.loading}</p>;
  if (labs.isError || active.isError) return <p role="alert">{labels.error}{" "}
    <button type="button" onClick={() => { void labs.refetch(); void active.refetch(); }}>
      {translate(locale, "progress.retry")}
    </button>
  </p>;
  if (!catalog?.length && !session) return <p className="empty-state">{labels.empty}</p>;
  const launchable = session?.state === "provisioning" && session.launch_action && session.launch_token;
  const signInRequired = start.error?.message === "unauthenticated";

  return (
    <section className="lab-control">
      {session && (
        <section className="lab-session lab-session-action" ref={sessionArea} tabIndex={-1}>
          <h2>{labels.session}</h2>
          <p>{labels.state}: {labels[session.state] ?? session.state}</p>
          <p>{labels.expires}: <time dateTime={session.expires_at}>{new Date(session.expires_at).toLocaleString(locale)}</time></p>
          <p>{labels.resets}: {session.reset_count}/{session.reset_limit}</p>
          <p>{translate(locale, launchable ? "journey.launchHelp" : "journey.recovered")}</p>
          {launchable && (
            <form action={session.launch_action} method="post" target="_blank" rel="noopener">
              <input name="launch_token" type="hidden" value={session.launch_token} />
              <button data-testid="lab-open" type="submit">{labels.open}</button>
            </form>
          )}
          <div className="lab-actions">
            <button disabled={reset.isPending || !["running", "paused"].includes(session.state)}
              onClick={() => reset.mutate(session.id)} type="button">{labels.reset}</button>
            <button disabled={finish.isPending} onClick={() => finish.mutate(session.id)} type="button">{labels.finish}</button>
          </div>
        </section>
      )}
      <div className="journey-grid lab-catalog-grid">
        {catalog?.map((lab) => {
          const card = labCards[lab.slug];
          const title = card?.title ? translate(locale, card.title) : lab.slug === "shop-lab" ? labels.shopTitle : lab.slug;
          return (
            <article className="lab-catalog-card" data-tone={card?.tone} data-lab={lab.slug} id={`lab-${lab.slug}`} key={lab.id}>
              <header>
                <h2>{title}</h2>
                {card && <p>{translate(locale, card.skill)}</p>}
                <p>{translate(locale, "lab.difficulty")} · {translate(locale, `passport.${lab.difficulty}`)}</p>
              </header>
              {card && <details>
                <summary>{translate(locale, "journey.task")}</summary>
                {lab.slug === "shop-lab" && <ShopLabBrief locale={locale} />}
                {lab.slug === "booking-refunds-lab" && <>
                  <p>{translate(locale, "practice.refunds.context")}</p>
                  <ul>
                    <li>{translate(locale, "practice.refunds.full")}</li>
                    <li>{translate(locale, "practice.refunds.half")}</li>
                    <li>{translate(locale, "practice.refunds.none")}</li>
                  </ul>
                  <p>{translate(locale, "practice.refunds.deliverable")}</p>
                  <p><Link href="/learn/wiki/requirements">{translate(locale, "practice.refunds.wiki")}</Link></p>
                  <p><Link href="/lab#lab-booking-lab">{translate(locale, "practice.booking.title")}</Link></p>
                </>}
                {card.brief && <p>{translate(locale, card.brief)}</p>}
              </details>}
              {lab.locked && lab.unlock_rule && (
                <div>
                  <p><span aria-hidden="true">🔒 </span>{translate(locale, "lab.unlockRequirements")}</p>
                  <LabUnlockRequirements
                    rule={lab.unlock_rule}
                    locale={locale}
                    skillName={taxonomy.data?.skills.find(({ slug }) => slug === lab.unlock_rule?.skill_slug)?.name}
                  />
                </div>
              )}
              {lab.slug === "booking-refunds-lab" && <div className="lab-report-guidance">
                <p>{translate(locale, "practice.refunds.submissionRule")}</p>
                <SubmissionAvailabilityNotice locale={locale} availability={reports.data?.[0]} />
              </div>}
              <button data-testid="lab-start" disabled={lab.locked || start.isPending || Boolean(session)}
                onClick={() => start.mutate(lab.id)} type="button">
                {lab.locked ? translate(locale, "lab.locked") :
                  start.isPending && start.variables === lab.id ? labels.starting : labels.start}
              </button>
            </article>
          );
        })}
      </div>
      <ReportPanel locale={locale} session={session ?? selected} reports={reports} />
      {signInRequired && <div className="lab-actions">
        <p role="alert">{labels.signInRequired}</p>
        <Link href="/login">{labels.signIn}</Link>
        <Link href="/register">{labels.register}</Link>
      </div>}
      {start.error?.message === "lab_locked" && <p role="alert">{translate(locale, "lab.unlockRequirements")}</p>}
      {((start.isError && !signInRequired && start.error.message !== "lab_locked") || reset.isError || finish.isError) && <p role="alert">{labels.error}</p>}
    </section>
  );
}
