"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent } from "react";

import { apiRequest } from "@/lib/api";
import { translate, type Locale } from "@/lib/i18n";

type Role = "recruiter" | "qa_lead" | "observer";
type Member = { user_id: string; email: string; role: Role | null };

export function JobAccessPanel({ jobId, locale }: { jobId: string; locale: Locale }) {
  const client = useQueryClient();
  const key = ["job-access", jobId];
  const path = `/me/jobs/${jobId}/access`;
  const roles = ["recruiter", "qa_lead", "observer"] as const;
  const members = useQuery({
    queryKey: key,
    queryFn: () => apiRequest<Member[]>(path),
    retry: false,
  });
  const save = useMutation({
    mutationFn: ({ userId, role }: { userId: string; role: string }) => apiRequest(`${path}/${userId}`, {
      method: "PUT", body: JSON.stringify({ role: role || null }),
    }),
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: key }),
        client.invalidateQueries({ queryKey: ["company-applications"] }),
      ]);
    },
  });
  function submit(event: FormEvent<HTMLFormElement>, userId: string) {
    event.preventDefault();
    save.mutate({ userId, role: String(new FormData(event.currentTarget).get("role") ?? "") });
  }
  if (members.isPending) return <p role="status">{translate(locale, "jobs.loading")}</p>;
  if (members.isError) return <p role="alert">{translate(locale, "jobs.error")}</p>;
  return (
    <section>
      <h3>{translate(locale, "jobs.teamAccess")}</h3>
      {members.data.length === 0 && <p>{translate(locale, "jobs.noTeamMembers")}</p>}
      {members.data.map((member) => (
        <form key={`${member.user_id}:${member.role}`} className="claim-form s4-form"
          onSubmit={(event) => submit(event, member.user_id)}>
          <label>{member.email}
            <select name="role" defaultValue={member.role ?? ""} disabled={save.isPending}>
              <option value="">{translate(locale, "jobs.noJobAccess")}</option>
              {roles.map((role) => <option key={role} value={role}>{translate(locale, `jobs.${role}`)}</option>)}
            </select>
          </label>
          <button type="submit" disabled={save.isPending}>{translate(locale, "jobs.saveAccess")}</button>
        </form>
      ))}
      {save.isSuccess && <p role="status">{translate(locale, "jobs.accessSaved")}</p>}
      {save.isError && <p role="alert">{translate(locale, "jobs.error")}</p>}
    </section>
  );
}
