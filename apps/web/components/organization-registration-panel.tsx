"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRef, useState, type FormEvent } from "react";

import { apiRequest } from "@/lib/api";
import { translate, type Locale, type MessageKey } from "@/lib/i18n";

type Document = { id: string; name: string; size: number; scan_status: "pending" | "clean" | "rejected" };
type Registration = {
  id: string; registration: string; is_verified: boolean; documents: Document[]; last_decision_reason: string | null;
  name: string; brand: string; website: string; city: string; industry: string; size: string;
};
type Labels = (key: string) => string;
const queryKey = ["company-registrations"];
const fields = [
  ["name", 160, true], ["brand", 160, false], ["website", 250, false],
  ["city", 100, true], ["industry", 100, true], ["size", 40, true],
] as const;

function orgError(t: Labels, error: Error) {
  if (error.message === "unauthenticated") return t("signInRequired");
  if (error.message === "validation_failed") return t("invalid");
  return t("error");
}

function RegistrationForm({ t, company, done }: { t: Labels; company?: Registration; done: () => void }) {
  const client = useQueryClient();
  const request = useRef<{ body: string; key: string } | null>(null);
  const save = useMutation({
    mutationFn: (body: string) => {
      if (company) {
        return apiRequest(`/me/organizations/${company.id}`, { method: "PUT", body });
      }
      if (!request.current || request.current.body !== body) {
        request.current = { body, key: crypto.randomUUID() };
      }
      return apiRequest("/me/organizations", {
        method: "POST", body, headers: { "Idempotency-Key": request.current.key },
      });
    },
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey }),
        client.invalidateQueries({ queryKey: ["job-organizations"] }),
      ]);
      done();
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    save.mutate(JSON.stringify(Object.fromEntries(new FormData(event.currentTarget))));
  }
  return (
    <form className="claim-form s4-form" onSubmit={submit}>
      {fields.map(([name, maxLength, required]) => (
        <label key={name}>{t(name)}
          <input name={name} maxLength={maxLength} required={required}
            type={name === "website" ? "url" : "text"} defaultValue={company?.[name]} />
        </label>
      ))}
      <button type="submit" disabled={save.isPending}>{t("save")}</button>
      <button type="button" disabled={save.isPending} onClick={done}>{t("cancel")}</button>
      {save.isError && <p role="alert">{orgError(t, save.error)}</p>}
    </form>
  );
}

function CompanyCard({ company, t }: { company: Registration; t: Labels }) {
  const client = useQueryClient();
  const [edit, setEdit] = useState(false);
  const mutation = useMutation({
    mutationFn: ({ path, init }: { path: string; init: RequestInit }) => apiRequest(path, init),
    onSuccess: () => client.invalidateQueries({ queryKey }),
  });
  const editable = ["draft", "rejected"].includes(company.registration);
  const documents = `/orgs/${company.id}/documents`;
  function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    mutation.mutate({ path: documents, init: { method: "POST", body: new FormData(form) } }, {
      onSuccess: () => form.reset(),
    });
  }
  return (
    <article className="passport-section s4-hash">
      <h2>{company.name}</h2>
      <p role="status">{t(company.registration === "legacy" ? (company.is_verified ? "approved" : "unverified") : company.registration)}</p>
      {company.registration === "rejected" && company.last_decision_reason && <p>{t("decisionReason")} {company.last_decision_reason}</p>}
      {edit && editable && <RegistrationForm company={company} t={t} done={() => setEdit(false)} />}
      {editable && !edit && <button type="button" onClick={() => setEdit(true)}>{t("edit")}</button>}
      <h3>{t("documents")}</h3>
      {company.documents.length === 0 && <p>{t("noDocuments")}</p>}
      <ul>{company.documents.map((item) => (
        <li key={item.id}>
          {item.scan_status === "clean"
            ? <a href={`/api/v1${documents}/${item.id}`} download>{item.name}</a>
            : <span>{item.name} · {t(item.scan_status === "rejected" ? "scanRejected" : "scanPending")}</span>}{" "}
          {editable && <button type="button" disabled={mutation.isPending} onClick={() => mutation.mutate({
            path: `${documents}/${item.id}`, init: { method: "DELETE" },
          })}>{t("remove")}</button>}
        </li>
      ))}</ul>
      {editable && <>
        <form className="claim-form s4-form" onSubmit={upload}>
          <label>{t("file")}<input type="file" name="file" accept=".pdf,.png,.jpg,.jpeg" required /></label>
          <button type="submit" disabled={mutation.isPending}>{t("upload")}</button>
        </form>
        <p>{t("fileHint")}</p>
        <button type="button" disabled={mutation.isPending || !company.documents.length || company.documents.some((item) => item.scan_status !== "clean")} onClick={() => mutation.mutate({
          path: `/me/organizations/${company.id}/submit`, init: { method: "POST" },
        })}>{t("submit")}</button>
      </>}
      {mutation.isError && <p role="alert">{orgError(t, mutation.error)}</p>}
    </article>
  );
}

export function OrganizationRegistrationPanel({ locale }: { locale: Locale }) {
  const t = (key: string) => translate(locale, `registration.${key}` as MessageKey);
  const [creating, setCreating] = useState(false);
  const companies = useQuery({
    queryKey, queryFn: () => apiRequest<Registration[]>("/me/organizations"), retry: false,
  });
  if (companies.isPending) return <p role="status">{t("loading")}</p>;
  if (companies.isError) return <>
    <p role="alert">{orgError(t, companies.error)}</p>
    {companies.error.message === "unauthenticated" && <Link href="/login">{t("login")}</Link>}
  </>;
  return (
    <>
      {!creating && <button type="button" onClick={() => setCreating(true)}>{t("add")}</button>}
      {creating && <RegistrationForm t={t} done={() => setCreating(false)} />}
      {companies.data.map((company) => <CompanyCard key={company.id} company={company} t={t} />)}
    </>
  );
}
