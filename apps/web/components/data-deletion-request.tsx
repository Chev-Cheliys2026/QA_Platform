"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { apiRequest } from "@/lib/api";

const endpoint = "/me/data-deletion";
const queryKey = ["data-deletion"];
type DeletionStatus = { status: "none" | "pending"; requested_at: string | null };
type Labels = Readonly<Record<"title" | "request" | "confirm" | "received" | "loading" | "error" | "retry", string>>;

export function DataDeletionRequest({ labels }: Readonly<{ labels: Labels }>) {
  const cache = useQueryClient();
  const [confirmed, setConfirmed] = useState(false);
  const request = useQuery({ queryKey, queryFn: () => apiRequest<DeletionStatus>(endpoint) });
  const create = useMutation({
    mutationFn: () => apiRequest<DeletionStatus>(endpoint, { method: "POST" }),
    onSuccess: (status) => { cache.setQueryData(queryKey, status); },
  });

  return (
    <section className="profile-settings" aria-labelledby="data-deletion-title">
      <h2 id="data-deletion-title">{labels.title}</h2>
      {request.isPending && <p role="status">{labels.loading}</p>}
      {request.isError && (
        <>
          <p role="alert">{labels.error}</p>
          <button type="button" onClick={() => void request.refetch()}>{labels.retry}</button>
        </>
      )}
      {request.data?.status === "pending" && <p role="status">{labels.received}</p>}
      {request.data?.status === "none" && (
        <form onSubmit={(event) => {
          event.preventDefault();
          if (confirmed && !create.isPending) create.mutate();
        }}>
          <label className="consent-check">
            <input name="confirm-data-deletion" type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} />
            {labels.confirm}
          </label>
          <button type="submit" disabled={!confirmed || create.isPending}>{labels.request}</button>
          {create.isPending && <p role="status">{labels.loading}</p>}
          {create.isError && <p role="alert">{labels.error}</p>}
        </form>
      )}
    </section>
  );
}
