"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { FormEvent } from "react";

import { apiRequest } from "@/lib/api";

const queryKey = ["notification-preferences"];
const endpoint = "/me/notification-preferences";
const fields = ["assessment_results", "application_updates", "contact_requests"] as const;
type Preferences = Record<(typeof fields)[number], boolean>;
type Labels = Record<(typeof fields)[number] | "loading" | "error" | "success" | "save", string>;

export function NotificationPreferencesPanel({ labels }: Readonly<{ labels: Labels }>) {
  const cache = useQueryClient();
  const preferences = useQuery({
    queryKey,
    queryFn: () => apiRequest<Preferences>(endpoint),
    refetchOnWindowFocus: false,
  });
  const save = useMutation({
    mutationFn: (values: Preferences) =>
      apiRequest<Preferences>(endpoint, { method: "PUT", body: JSON.stringify(values) }),
    onSuccess: (values) => { cache.setQueryData(queryKey, values); },
  });
  if (preferences.isPending) return <p role="status">{labels.loading}</p>;
  if (preferences.isError) return <p role="alert">{labels.error}</p>;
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
    <form className="auth-form" onSubmit={submit} onChange={() => save.reset()}>
      <fieldset disabled={save.isPending}>
        {fields.map((field) => (
          <label className="consent-check" key={field}>
            <input type="checkbox" name={field} defaultChecked={values[field]} />
            {labels[field]}
          </label>
        ))}
        <button type="submit">{labels.save}</button>
      </fieldset>
      {save.isError && <p role="alert">{labels.error}</p>}
      {save.isSuccess && <p role="status">{labels.success}</p>}
    </form>
  );
}
