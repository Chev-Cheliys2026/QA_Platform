"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { apiRequest } from "@/lib/api";
import { BookingWorkbench } from "@/components/booking-workbench";
import { ShopLabBrief } from "@/components/shop-lab-brief";
import { ReportPanel, SubmissionAvailabilityNotice, useReportSubmissions, type Report } from "@/components/report-panel";
import { type Locale, type MessageKey, translate } from "@/lib/i18n";
import { type LabCatalogEntry, labCatalogKey } from "@/lib/lab-unlocks";
import { LabUnlockRequirements } from "@/components/lab-unlock-requirements";
import { bookingLabSlug, bookingPracticePath, firstPracticeStep, isBookingBuild, isOrdersBuild, ordersLabSlug, ordersPracticePath, refundsLabSlug } from "@/lib/learning";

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

function OrdersSessionTime({ expiresAt, locale }: { expiresAt: string; locale: Locale }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const interval = window.setInterval(() => setNow(Date.now()), 15000);
    return () => window.clearInterval(interval);
  }, []);
  const remaining = Math.max(0, Math.ceil((Date.parse(expiresAt) - now) / 60000));
  return <p data-orders-time>{translate(locale, remaining > 0 ? "ordersMission.minutesLeft" : "ordersMission.expired")
    .replace("{minutes}", new Intl.NumberFormat(locale).format(remaining))}</p>;
}

export function LabPanel({ locale, bookingWorkspace = false, ordersStandUrl }: {
  locale: Locale; bookingWorkspace?: boolean; ordersStandUrl?: string;
}) {
  const t = (key: MessageKey) => translate(locale, key);
  const label = (key: string) => t(`lab.${key}` as MessageKey);
  const [selected, setSelected] = useState<Session>();
  const [prepared, setPrepared] = useState<Report>();
  const [observationVersion, setObservationVersion] = useState(0);
  const [confirmReset, setConfirmReset] = useState(false);
  const ordersWorkspace = Boolean(ordersStandUrl);
  const startKey = useRef<string | undefined>(undefined);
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
  const reportBuild = bookingWorkspace ? isBookingBuild : ordersWorkspace ? isOrdersBuild : undefined;
  const current = active.data?.find((item) => item.id === selected?.id)
    ?? active.data?.find(({ build }) => reportBuild?.(build))
    ?? active.data?.[0];
  const session = current && selected?.id === current.id ? { ...selected, ...current } : current;
  const selectedId = selected?.id;
  const bookingLab = catalog?.find(({ slug }) => slug === bookingLabSlug);
  const otherSession = session && reportBuild && !reportBuild(session.build);
  const reportSession = session ?? selected;
  const ordersLab = ordersWorkspace ? catalog?.find(({ slug }) => slug === ordersLabSlug) : undefined;
  const bookingPassed = bookingWorkspace && firstPracticeStep([], reports.data ?? []) === "passport";

  useEffect(() => {
    if (bookingPassed) void query.invalidateQueries({ queryKey: labCatalogKey });
  }, [bookingPassed, query]);

  useEffect(() => {
    const target = window.location.hash.slice(1);
    if (catalog && active.isSuccess && (target === "submissions-heading" || catalog.some(({ slug }) => target === `lab-${slug}`))) {
      const section = document.getElementById(target);
      section?.scrollIntoView();
      if (target === "submissions-heading") section?.focus({ preventScroll: true });
    }
  }, [catalog, active.isSuccess]);

  useEffect(() => {
    if (selectedId && !bookingWorkspace) {
      sessionArea.current?.scrollIntoView({ block: "nearest" });
      sessionArea.current?.focus({ preventScroll: true });
    }
  }, [selectedId, bookingWorkspace]);

  const start = useMutation({
    mutationFn: (id: string) => {
      const key = ordersWorkspace ? (startKey.current ??= sessionRequestKey()) : sessionRequestKey();
      return apiRequest<Session>(`/labs/${id}/sessions`, {
        method: "POST",
        headers: { "Idempotency-Key": key },
      });
    },
    onSuccess: (value) => {
      startKey.current = undefined;
      setSelected(value);
      query.setQueryData<Session[]>(activeKey, (items) => [value, ...(items ?? []).filter(({ id }) => id !== value.id)]);
      void query.invalidateQueries({ queryKey: activeKey });
    },
    onError: (error) => {
      void query.invalidateQueries({ queryKey: activeKey });
      if (error.message === "lab_locked") void query.invalidateQueries({ queryKey: labCatalogKey });
    },
  });
  function clearObservations() {
    setPrepared(undefined);
    setObservationVersion((version) => version + 1);
  }

  const reset = useMutation({
    mutationFn: (id: string) => apiRequest<Reset>(`/lab-sessions/${id}/reset`, { method: "POST" }),
    onSuccess: () => {
      clearObservations();
      setConfirmReset(false);
      if (ordersWorkspace) sessionArea.current?.focus({ preventScroll: true });
      return query.invalidateQueries({ queryKey: activeKey });
    },
  });
  const finish = useMutation({
    mutationFn: (id: string) => apiRequest<Session>(`/lab-sessions/${id}/finish`, { method: "POST" }),
    onSuccess: (value) => {
      startKey.current = undefined;
      setConfirmReset(false);
      query.setQueryData<Session[]>(activeKey, (items) => items?.filter(({ id }) => id !== value.id));
      setSelected(value);
      clearObservations();
      return query.invalidateQueries({ queryKey: activeKey });
    },
  });
  if (labs.isPending || active.isPending) return <p role="status">{label("loading")}</p>;
  if (ordersWorkspace && active.error?.message === "unauthenticated") return <div className="lab-actions">
    <p role="status">{label("signInRequired")}</p>
    <Link href="/login">{label("signIn")}</Link>
  </div>;
  if (labs.isError || active.isError) return <p role="alert">{label("error")}{" "}
    <button type="button" onClick={() => { void labs.refetch(); void active.refetch(); }}>
      {translate(locale, "progress.retry")}
    </button>
  </p>;
  if (!bookingWorkspace && !ordersWorkspace && !catalog?.length && !session) return <p className="empty-state">{label("empty")}</p>;
  const launchable = !bookingWorkspace && session?.state === "provisioning" && session.launch_action && session.launch_token;
  const running = session && ["running", "paused"].includes(session.state);
  const ordersReport = ordersWorkspace ? reports.data?.find(({ report }) => isOrdersBuild(report.build)) : undefined;
  const ordersDraft = ordersReport && ["draft", "needs_revision"].includes(ordersReport.state);
  const ordersReportLink = ordersReport && <a className="journey-primary" href="#submissions-heading">
    {t(ordersDraft ? "ordersMission.toDraft" : "ordersMission.toStatus")}
  </a>;
  const recoverStart = ordersLab && start.isError && session?.state === "provisioning";
  const signInRequired = start.error?.message === "unauthenticated";

  const SessionHeading = bookingWorkspace || ordersWorkspace ? "h3" : "h2";
  const sessionControls = session && !otherSession && (
    <section className="lab-session lab-session-action" id="lab-session-controls" ref={sessionArea} tabIndex={-1}>
      <SessionHeading>{label("session")}</SessionHeading>
      <p>{label("state")}: {label(session.state)}</p>
      <p>{label("expires")}: <time dateTime={session.expires_at}>{new Date(session.expires_at).toLocaleString(locale)}</time></p>
      {ordersWorkspace && <OrdersSessionTime expiresAt={session.expires_at} locale={locale} />}
      <p>{label("resets")}: {session.reset_count}/{session.reset_limit}</p>
      {!bookingWorkspace && !ordersWorkspace && <p>{t(launchable ? "journey.launchHelp" : "journey.recovered")}</p>}
      {ordersWorkspace && <>
        <p>{t(launchable || running ? "journey.launchHelp" : "ordersMission.launchUnavailable")}</p>
        {running && <a className={ordersReport ? undefined : "journey-primary"} href={ordersStandUrl}
          target="_blank" rel="noopener" data-testid="orders-reopen">{t("ordersMission.open")}</a>}
        {recoverStart && <button type="button" onClick={() => start.mutate(ordersLab.id)}>{t("progress.retry")}</button>}
        {ordersReportLink}
      </>}
      {launchable && (
        <form action={session.launch_action} method="post" target="_blank" rel="noopener">
          <input name="launch_token" type="hidden" value={session.launch_token} />
          <button className={ordersWorkspace && !ordersReport ? "journey-primary" : undefined} data-testid="lab-open" type="submit">
            {ordersWorkspace ? t("ordersMission.open") : label("open")}
          </button>
        </form>
      )}
      <div className="lab-actions">
        <button disabled={reset.isPending || !running || (ordersWorkspace && session.reset_count >= session.reset_limit)}
          aria-expanded={ordersWorkspace ? confirmReset : undefined}
          onClick={() => ordersWorkspace ? setConfirmReset((open) => !open) : reset.mutate(session.id)}
          type="button">{label("reset")}</button>
        <button disabled={finish.isPending || (ordersWorkspace && reset.isPending)}
          onClick={() => finish.mutate(session.id)} type="button">{label("finish")}</button>
      </div>
      {ordersWorkspace && confirmReset && <div className="lab-actions">
        <p>{t("ordersMission.resetEffect")}</p>
        <button disabled={reset.isPending || !running || session.reset_count >= session.reset_limit}
          onClick={() => reset.mutate(session.id)} type="button">{t("ordersMission.confirmReset")}</button>
      </div>}
    </section>
  );
  const reportPanel = <ReportPanel
    locale={locale}
    session={reportSession && (!reportBuild || reportBuild(reportSession.report_build)) ? reportSession : undefined}
    reports={reports}
    prepared={prepared?.build === reportSession?.report_build ? prepared : undefined}
    onDraftClose={() => setPrepared(undefined)}
    filterBuild={reportBuild}
    refundsAvailable={bookingWorkspace && Boolean(catalog?.some(({ slug, locked }) => slug === refundsLabSlug && !locked))}
  />;
  const errors = <>
      {signInRequired && <div className="lab-actions">
        <p role="alert">{label("signInRequired")}</p>
        <Link href="/login">{label("signIn")}</Link>
        <Link href="/register">{label("register")}</Link>
      </div>}
      {start.error?.message === "lab_locked" && <p role="alert">{t("lab.unlockRequirements")}</p>}
      {((start.isError && !signInRequired && start.error.message !== "lab_locked") || reset.isError || finish.isError) && <p role="alert">{label("error")}</p>}
  </>;

  if (ordersWorkspace) {
    const canStartOrders = ordersLab && !ordersLab.locked && !session;
    return <div className="booking-workspace-grid orders-workspace-grid">
      <section className="booking-workspace-panel orders-brief" aria-labelledby="orders-brief">
        <h2 id="orders-brief">{t("ordersMission.brief")}</h2>
        <p>{t("practice.orders.brief")}</p>
        <p>{t("ordersMission.scope")}</p>
      </section>
      <section className="booking-workspace-panel" aria-labelledby="orders-stand">
        <h2 id="orders-stand">{t("ordersMission.stand")}</h2>
        {otherSession && <p role="status">{t("workspace.otherSession")} <Link href="/lab#lab-session-controls">{t("journey.catalogTitle")}</Link></p>}
        {!ordersLab && <p role="status">{label("empty")}</p>}
        {ordersLab?.locked && <p role="status">{t("lab.unlockRequirements")}</p>}
        {canStartOrders && <button className={ordersReport ? undefined : "journey-primary"} type="button"
          disabled={start.isPending} onClick={() => start.mutate(ordersLab.id)}>
          {start.isPending ? label("starting") : t("ordersMission.start")}
        </button>}
        {(!session || otherSession) && ordersReportLink}
        {sessionControls}
        {errors}
      </section>
      <section className="booking-workspace-panel orders-checks" aria-labelledby="orders-checks">
        <h2 id="orders-checks">{t("ordersMission.checks")}</h2>
        <ol>
          <li>{t("ordersMission.checkPack")}</li>
          <li>{t("ordersMission.checkShip")}</li>
          <li>{t("ordersMission.checkSkip")}</li>
        </ol>
        <h3>{t("ordersMission.deliverable")}</h3>
        <p>{t("ordersMission.report")}</p>
      </section>
      <div className="booking-workspace-steps">{reportPanel}</div>
    </div>;
  }

  if (bookingWorkspace) {
    return (
      <div className="booking-workspace-grid">
        <section className="booking-workspace-panel booking-rule-panel" aria-labelledby="booking-brief">
          <h2 id="booking-brief">{t("workbench.ruleTitle")}</h2>
          <p>{t("workbench.rule")}</p>
          <Link href="/learn/wiki/requirements">{t("workspace.wiki")}</Link>
        </section>
        <div className="booking-workspace-steps">
          {otherSession ? <p role="status">{t("workspace.otherSession")} <Link href="/lab">{t("journey.catalogTitle")}</Link></p> : bookingLab && !bookingLab.locked ? (
            <BookingWorkbench key={observationVersion} locale={locale} onDraft={setPrepared}
              getSession={async () => session ?? await start.mutateAsync(bookingLab.id)} />
          ) : <p role="status">{bookingLab?.locked ? t("lab.locked") : label("empty")}</p>}
          {errors}
          {reportPanel}
          {sessionControls}
        </div>
      </div>
    );
  }

  return (
    <section className="lab-control">
      {sessionControls}
      <div className="journey-grid lab-catalog-grid">
        {catalog?.map((lab) => {
          const card = labCards[lab.slug];
          const title = card?.title ? translate(locale, card.title) : lab.slug === "shop-lab" ? label("shopTitle") : lab.slug;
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
                  <p><Link href={bookingPracticePath}>{translate(locale, "practice.booking.title")}</Link></p>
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
                {!lab.locked && session && (
                  <p><a href="#lab-session-controls">{t("reviewOutcome.activeStand")}</a></p>
                )}
              </div>}
              {lab.slug === bookingLabSlug ? (
                <Link className="journey-primary" href={bookingPracticePath}>{t("firstPractice.practice.action")}</Link>
              ) : lab.slug === ordersLabSlug ? (
                <Link className="journey-primary" href={ordersPracticePath}>{t("ordersMission.details")}</Link>
              ) : (
                <button data-testid="lab-start" disabled={lab.locked || start.isPending || Boolean(session)}
                  onClick={() => start.mutate(lab.id)} type="button">
                  {lab.locked ? t("lab.locked") : start.isPending && start.variables === lab.id ? label("starting") : label("start")}
                </button>
              )}
            </article>
          );
        })}
      </div>
      {reportPanel}
      {errors}
    </section>
  );
}
