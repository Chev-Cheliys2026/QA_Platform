"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { apiRequest } from "@/lib/api";
import { translate, type Locale, type MessageKey } from "@/lib/i18n";

type Organization = { id: string; name: string; is_verified: boolean };
type Decision = { id: number; actor_user_id: string; verified: boolean; reason: string; created_at: string };
type Details = Organization & {
  decisions: Decision[];
  registration: string;
  brand: string;
  website: string;
  city: string;
  industry: string;
  size: string;
  documents: { id: string; name: string }[];
};
type OrganizationPage = { next: string | null; previous: string | null; results: Organization[] };

const listKey = ["admin-organizations"];
const pageSize = 25;

function label(locale: Locale, key: string) {
  return translate(locale, `organizations.${key}` as MessageKey);
}

function status(locale: Locale, verified: boolean) {
  return label(locale, verified ? "verified" : "unverified");
}

function DecisionPanel({ id, locale }: { id: string; locale: Locale }) {
  const t = (key: string) => label(locale, key);
  const client = useQueryClient();
  const path = `/admin/orgs/${id}/verification`;
  const key = ["admin-organization-verification", id];
  const details = useQuery({ queryKey: key, queryFn: () => apiRequest<Details>(path), retry: false });
  const [reason, setReason] = useState("");
  const mutation = useMutation({
    mutationFn: (verified: boolean) => apiRequest<void>(path, {
      method: "PUT", body: JSON.stringify({ verified, reason: reason.trim() }),
    }),
    onSuccess: async () => {
      setReason("");
      await Promise.all([
        client.invalidateQueries({ queryKey: key }),
        client.invalidateQueries({ queryKey: listKey }),
      ]);
    },
  });
  const [confirmRevoke, setConfirmRevoke] = useState(false);
  const revokeEvidence = useMutation({
    mutationFn: (reasonCode: string) => apiRequest<{ revoked: number }>(`/admin/orgs/${id}/evidence/revoke`, {
      method: "POST", body: JSON.stringify({ reason: reasonCode }),
    }),
    onSuccess: () => setConfirmRevoke(false),
  });
  if (details.isPending) return <p role="status">{t("loading")}</p>;
  if (details.isError) return <p role="alert">{t(details.error.message === "forbidden" ? "forbidden" : "error")}</p>;
  const organization = details.data;
  const reviewable = ["legacy", "pending", "approved"].includes(organization.registration);
  const registrationLabel = (key: string) => translate(locale, `registration.${key}` as MessageKey);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    mutation.mutate(!organization.is_verified);
  }
  const dates = new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Tashkent" });
  return (
    <section className="passport-section">
      <h2>{organization.name}</h2>
      <p role="status">{status(locale, organization.is_verified)}</p>
      {organization.registration !== "legacy" && <p>{registrationLabel(organization.registration)}</p>}
      <dl>{(["brand", "website", "city", "industry", "size"] as const).map((key) =>
        organization[key] && <div key={key}><dt>{registrationLabel(key)}</dt><dd>{organization[key]}</dd></div>)}</dl>
      {organization.documents.length > 0 && <>
        <h3>{translate(locale, "registration.documents")}</h3>
        <ul>{organization.documents.map((document) => (
          <li key={document.id}><a href={`/api/v1/orgs/${id}/documents/${document.id}`} download>{document.name}</a></li>
        ))}</ul>
      </>}
      {reviewable && <form className="claim-form s4-form" onSubmit={submit}>
        <label>
          {t("reason")}
          <input name="reason" value={reason} onChange={(event) => setReason(event.target.value)}
            required maxLength={80} pattern="(?:[a-zA-Z0-9_]|-)+" aria-describedby="org-reason-hint" />
          <small id="org-reason-hint">{t("reasonHint")}</small>
        </label>
        <button type="submit" disabled={mutation.isPending}>
          {t(organization.is_verified ? "revoke" : "verify")}
        </button>
        {organization.registration === "pending" && <button type="button" disabled={mutation.isPending || !/^[-a-zA-Z0-9_]+$/.test(reason.trim())}
          onClick={() => mutation.mutate(false)}>{translate(locale, "registration.reject")}</button>}
      </form>}
      {mutation.isError && <p role="alert">{t(mutation.error.message === "forbidden" ? "forbidden" : "error")}</p>}
      <form className="claim-form" onSubmit={event => {
        event.preventDefault();
        if (confirmRevoke) revokeEvidence.mutate(String(new FormData(event.currentTarget).get("evidenceReason")));
      }}>
        <h3>{translate(locale, "tasks.organizationRevoke")}</h3>
        <label>{translate(locale, "tasks.reason")}<select name="evidenceReason">
          <option value="assessment_error">{translate(locale, "tasks.assessment_error")}</option>
          <option value="integrity_issue">{translate(locale, "tasks.integrity_issue")}</option>
          <option value="policy_violation">{translate(locale, "tasks.policy_violation")}</option>
        </select></label>
        <label><input type="checkbox" checked={confirmRevoke} onChange={event => setConfirmRevoke(event.currentTarget.checked)} />{" "}
          {translate(locale, "tasks.confirmOrganizationRevoke")}</label>
        <button type="submit" disabled={!confirmRevoke || revokeEvidence.isPending}>
          {translate(locale, "tasks.withdraw")}
        </button>
        {revokeEvidence.isSuccess && <p role="status">{translate(locale, "tasks.revokedCount")} · {revokeEvidence.data.revoked}</p>}
        {revokeEvidence.isError && <p role="alert">{translate(locale, "tasks.error")}</p>}
      </form>
      <h3>{t("history")}</h3>
      {organization.decisions.length === 0 && <p>{t("emptyHistory")}</p>}
      <ul>
        {organization.decisions.map((decision) => (
          <li key={decision.id}>
            <strong>{t(decision.verified ? "verified" : "revoked")}</strong>{" · "}
            <time dateTime={decision.created_at}>{dates.format(new Date(decision.created_at))}</time>
            <div>{t("reason")} {decision.reason}</div>
            <div className="s4-hash">{t("actor")} {decision.actor_user_id}</div>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function OrganizationVerificationPanel({ locale }: { locale: Locale }) {
  const t = (key: string) => label(locale, key);
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState("");
  const organizations = useQuery({
    queryKey: [...listKey, offset],
    queryFn: () => apiRequest<OrganizationPage>(`/admin/orgs?limit=${pageSize}&offset=${offset}`),
    retry: false,
  });
  if (organizations.isPending) return <p role="status">{t("loading")}</p>;
  if (organizations.isError) return <p role="alert">{t(["unauthenticated", "forbidden"].includes(organizations.error.message) ? "forbidden" : "error")}</p>;
  const page = organizations.data;
  return (
    <>
      <section className="passport-section">
        {page.results.length > 0 ? (
          <label className="claim-form">
            {t("select")}
            <select value={selected} onChange={(event) => setSelected(event.target.value)}>
              <option value="">{t("choose")}</option>
              {page.results.map((organization) => (
                <option value={organization.id} key={organization.id}>
                  {organization.name} — {status(locale, organization.is_verified)}
                </option>
              ))}
            </select>
          </label>
        ) : <p>{t("empty")}</p>}
        {(page.next || page.previous) && <div className="account-actions">
          <button type="button" disabled={!page.previous} onClick={() => { setSelected(""); setOffset(offset - pageSize); }}>{t("previous")}</button>
          <button type="button" disabled={!page.next} onClick={() => { setSelected(""); setOffset(offset + pageSize); }}>{t("next")}</button>
        </div>}
      </section>
      {selected && <DecisionPanel key={selected} id={selected} locale={locale} />}
    </>
  );
}
