"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { apiRequest } from "@/lib/api";

type Labels = {
  loading: string;
  error: string;
  rotate: string;
  revoke: string;
  enroll: string;
  confirm: string;
  code: string;
  secret: string;
  recovery: string;
  withdraw: string;
  empty: string;
  success: string;
};
type Consent = { id: string; purpose: string; locale: string; accepted_at: string };
type Enrollment = { secret: string; recovery_codes: string[] };

export function AccountPanel({
  mode,
  labels,
}: Readonly<{ mode: "security" | "consents"; labels: Labels }>) {
  const client = useQueryClient();
  const [enrollment, setEnrollment] = useState<Enrollment>();
  const consents = useQuery({
    queryKey: ["my-consents"],
    queryFn: () => apiRequest<Consent[]>("/me/consents"),
    enabled: mode === "consents",
  });
  const action = useMutation({
    mutationFn: (path: string) => apiRequest(path, { method: "POST", body: "{}" }),
  });
  const enroll = useMutation({
    mutationFn: () => apiRequest<Enrollment>("/auth/2fa/enroll", { method: "POST", body: "{}" }),
    onSuccess: setEnrollment,
  });
  const confirm = useMutation({
    mutationFn: (code: string) =>
      apiRequest("/auth/2fa/enroll/confirm", {
        method: "POST",
        body: JSON.stringify({ code }),
      }),
  });
  const withdraw = useMutation({
    mutationFn: (receiptId: string) =>
      apiRequest("/me/consents/withdraw", {
        method: "POST",
        body: JSON.stringify({ receipt_id: receiptId }),
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["my-consents"] }),
  });

  function confirmCode(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    confirm.mutate(String(new FormData(event.currentTarget).get("code")));
  }

  if (mode === "consents") {
    if (consents.isPending) return <p role="status">{labels.loading}</p>;
    if (consents.isError) return <p role="alert">{labels.error}</p>;
    if (!consents.data?.length) return <p>{labels.empty}</p>;
    return (
      <ul className="account-list">
        {consents.data.map((consent) => (
          <li key={consent.id}>
            <span>{consent.purpose}</span>
            <span>{consent.locale}</span>
            <button onClick={() => withdraw.mutate(consent.id)} type="button">
              {labels.withdraw}
            </button>
          </li>
        ))}
      </ul>
    );
  }

  return (
    <section className="security-actions">
      <button onClick={() => action.mutate("/auth/sessions/rotate")} type="button">
        {labels.rotate}
      </button>
      <button onClick={() => action.mutate("/auth/sessions/revoke-all")} type="button">
        {labels.revoke}
      </button>
      <button onClick={() => enroll.mutate()} type="button">
        {labels.enroll}
      </button>
      {enrollment && (
        <div className="recovery-block">
          <p>{labels.secret}</p>
          <code>{enrollment.secret}</code>
          <p>{labels.recovery}</p>
          <ul>{enrollment.recovery_codes.map((code) => <li key={code}><code>{code}</code></li>)}</ul>
          <form onSubmit={confirmCode}>
            <label><span>{labels.code}</span><input inputMode="numeric" maxLength={6} name="code" required /></label>
            <button type="submit">{labels.confirm}</button>
          </form>
        </div>
      )}
      {(action.isSuccess || confirm.isSuccess) && <p role="status">{labels.success}</p>}
      {(action.isError || enroll.isError || confirm.isError) && <p role="alert">{labels.error}</p>}
    </section>
  );
}
