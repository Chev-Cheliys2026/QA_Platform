"use client";

import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { FormEvent } from "react";

import { apiRequest } from "@/lib/api";

const queryKey = ["notification-preferences"];
const endpoint = "/me/notification-preferences";
const fields = ["assessment_results", "application_updates", "contact_requests"] as const;
type Preferences = Record<(typeof fields)[number], boolean>;
type Labels = Record<(typeof fields)[number] | "loading" | "error" | "success" | "save" | "retry" | "signIn" | "signInRequired" | "denied" | "rateLimited", string>;

export function NotificationPreferencesPanel({ labels }: Readonly<{ labels: Labels }>) {
  const cache = useQueryClient();
  const preferences = useQuery({
    queryKey,
    queryFn: () => apiRequest<Preferences>(endpoint),
    refetchOnWindowFocus: false,
    retry: false,
  });
  const save = useMutation({
    mutationFn: (values: Preferences) =>
      apiRequest<Preferences>(endpoint, { method: "PUT", body: JSON.stringify(values) }),
    onSuccess: (values) => { cache.setQueryData(queryKey, values); },
  });
  function errorLabel(error: Error) {
    if (error.message === "unauthenticated") return labels.signInRequired;
    if (error.message === "forbidden") return labels.denied;
    if (error.message === "rate_limited") return labels.rateLimited;
    return labels.error;
  }

  if (preferences.isPending) {
    return <div className="auth-form notification-preferences" aria-busy="true"><p role="status">{labels.loading}</p></div>;
  }
  if (preferences.isError) {
    return (
      <div className="auth-form notification-preferences">
        <p role="alert">{errorLabel(preferences.error)}</p>
        {preferences.error.message === "unauthenticated" ? (
          <Link href="/login">{labels.signIn}</Link>
        ) : preferences.error.message !== "forbidden" && (
          <button type="button" onClick={() => void preferences.refetch()}>{labels.retry}</button>
        )}
      </div>
    );
  }
  const values = preferences.data;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    save.mutate({
      assessment_results: data.has("assessment_results"),
      application_updates: data.has("application_updates"),
      contact_requests: data.has("contact_requests"),
    });
  }

  return (
    <form className="auth-form notification-preferences" onSubmit={submit} onChange={() => save.reset()}>
      <fieldset disabled={save.isPending}>
        {fields.map((field) => (
          <label className="consent-check" key={field}>
            <input type="checkbox" name={field} defaultChecked={values[field]} />
            {labels[field]}
          </label>
        ))}
        <button type="submit">{labels.save}</button>
      </fieldset>
      {save.isError && <p role="alert">{errorLabel(save.error)}</p>}
      {save.isSuccess && <p role="status">{labels.success}</p>}
    </form>
  );
}
