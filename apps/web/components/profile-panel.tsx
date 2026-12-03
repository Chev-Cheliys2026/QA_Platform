"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent } from "react";

import { apiRequest } from "@/lib/api";

type Profile = {
  locale: string;
  display_name: string;
  city: string;
  goal: string;
  experience_years: number | null;
  work_formats: string[];
  hours_per_week: number | null;
  open_to_offers: boolean;
};
type Visibility = { mode: string; public_id: string };
type Grant = {
  id: string;
  organization_id: string;
  purpose: string;
  contact_access: boolean;
  expires_at: string;
  revoked: boolean;
};
type Labels = Record<string, string>;

export function ProfilePanel({ labels }: Readonly<{ labels: Labels }>) {
  const queryClient = useQueryClient();
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiRequest<Profile>("/me/profile") });
  const visibility = useQuery({ queryKey: ["visibility"], queryFn: () => apiRequest<Visibility>("/me/visibility") });
  const grants = useQuery({ queryKey: ["grants"], queryFn: () => apiRequest<Grant[]>("/me/visibility-grants") });
  const refresh = () => queryClient.invalidateQueries();
  const saveProfile = useMutation({
    mutationFn: (payload: Partial<Profile>) => apiRequest<Profile>("/me/profile", { method: "PATCH", body: JSON.stringify(payload) }),
    onSuccess: refresh,
  });
  const saveVisibility = useMutation({
    mutationFn: (mode: string) => apiRequest<Visibility>("/me/visibility", { method: "PUT", body: JSON.stringify({ mode }) }),
    onSuccess: refresh,
  });
  const createGrant = useMutation({
    mutationFn: (payload: Record<string, unknown>) => apiRequest<Grant>("/me/visibility-grants", { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: refresh,
  });
  const revokeGrant = useMutation({
    mutationFn: (id: string) => apiRequest(`/me/visibility-grants/${id}/revoke`, { method: "POST", body: JSON.stringify({ reason: "" }) }),
    onSuccess: refresh,
  });

  function submitProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    saveProfile.mutate({
      locale: String(data.get("locale") ?? "uz-Latn-UZ"),
      display_name: String(data.get("displayName") ?? ""),
      city: String(data.get("city") ?? ""),
      goal: String(data.get("goal") ?? ""),
      experience_years: data.get("experience") ? Number(data.get("experience")) : null,
      work_formats: data.getAll("workFormat").map(String),
      hours_per_week: data.get("hours") ? Number(data.get("hours")) : null,
      open_to_offers: data.get("openToOffers") === "on",
    });
  }

  function submitGrant(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    createGrant.mutate({
      organization_id: data.get("organizationId"),
      purpose: data.get("purpose"),
      contact_access: data.get("contactAccess") === "on",
      expires_at: new Date(String(data.get("expiresAt"))).toISOString(),
    });
  }

  if (profile.isPending || visibility.isPending || grants.isPending) return <p role="status">{labels.loading}</p>;
  if (profile.isError || visibility.isError || grants.isError) return <p role="alert">{labels.error}</p>;
  return (
    <div className="candidate-grid">
      <form className="auth-form" onSubmit={submitProfile}>
        <h2>{labels.details}</h2>
        <label><span>{labels.language}</span><select defaultValue={profile.data?.locale} name="locale"><option value="uz-Latn-UZ">{labels.uz}</option><option value="ru-UZ">{labels.ru}</option><option value="en">{labels.en}</option></select></label>
        <label><span>{labels.displayName}</span><input defaultValue={profile.data?.display_name} maxLength={80} name="displayName" /></label>
        <label><span>{labels.city}</span><input defaultValue={profile.data?.city} maxLength={80} name="city" /></label>
        <label><span>{labels.goal}</span><select defaultValue={profile.data?.goal} name="goal"><option value="">—</option><option value="first_job">{labels.firstJob}</option><option value="upskill">{labels.upskill}</option><option value="automation">{labels.automation}</option><option value="leadership">{labels.leadership}</option><option value="hiring">{labels.hiring}</option></select></label>
        <label><span>{labels.experience}</span><input defaultValue={profile.data?.experience_years ?? ""} max={60} min={0} name="experience" type="number" /></label>
        <fieldset><legend>{labels.workFormats}</legend>{["remote", "hybrid", "onsite"].map((format) => <label className="consent-check" key={format}><input defaultChecked={profile.data?.work_formats.includes(format)} name="workFormat" type="checkbox" value={format} /><span>{labels[format]}</span></label>)}</fieldset>
        <label><span>{labels.hours}</span><input defaultValue={profile.data?.hours_per_week ?? ""} max={80} min={1} name="hours" type="number" /></label>
        <label className="consent-check"><input defaultChecked={profile.data?.open_to_offers} name="openToOffers" type="checkbox" /><span>{labels.openToOffers}</span></label>
        <button disabled={saveProfile.isPending} type="submit">{labels.save}</button>
      </form>
      <section className="profile-settings">
        <h2>{labels.visibility}</h2>
        <label><span>{labels.mode}</span><select onChange={(event) => saveVisibility.mutate(event.target.value)} value={visibility.data?.mode}>{["private", "link", "employers", "public"].map((mode) => <option key={mode} value={mode}>{labels[mode]}</option>)}</select></label>
        <p className="mono-line">{labels.publicId}: {visibility.data?.public_id}</p>
        <h2>{labels.grants}</h2>
        <form className="grant-form" onSubmit={submitGrant}>
          <label><span>{labels.organizationId}</span><input name="organizationId" required /></label>
          <label><span>{labels.purpose}</span><input maxLength={64} name="purpose" list="profile-grant-purposes" required />
            <datalist id="profile-grant-purposes"><option value="employer_task_assignment">{labels.taskGrant}</option></datalist></label>
          <label><span>{labels.expiresAt}</span><input name="expiresAt" required type="datetime-local" /></label>
          <label className="consent-check"><input name="contactAccess" type="checkbox" /><span>{labels.contactAccess}</span></label>
          <button disabled={createGrant.isPending} type="submit">{labels.createGrant}</button>
        </form>
        <ul className="account-list">{grants.data?.map((grant) => <li key={grant.id}><span>{grant.purpose}</span><span>{grant.revoked ? labels.revoked : labels.active}</span><button disabled={grant.revoked || revokeGrant.isPending} onClick={() => revokeGrant.mutate(grant.id)} type="button">{labels.revoke}</button></li>)}</ul>
        {(saveProfile.isSuccess || saveVisibility.isSuccess || createGrant.isSuccess || revokeGrant.isSuccess) && <p role="status">{labels.success}</p>}
        {(saveProfile.isError || saveVisibility.isError || createGrant.isError || revokeGrant.isError) && <p role="alert">{labels.error}</p>}
      </section>
    </div>
  );
}
