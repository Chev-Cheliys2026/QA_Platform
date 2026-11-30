"use client";

import { useState } from "react";

type Labels = Readonly<{ download: string; pending: string; error: string }>;

export function DataExportButton({ labels }: Readonly<{ labels: Labels }>) {
  const [state, setState] = useState<"idle" | "pending" | "failed">("idle");

  async function download() {
    setState("pending");
    try {
      const response = await fetch("/api/v1/me/data-export", { cache: "no-store" });
      if (!response.ok || !response.headers.get("Content-Disposition")?.startsWith("attachment;")) {
        setState("failed");
        return;
      }
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = "qa-uz-data-export.json";
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setState("idle");
    } catch {
      setState("failed");
    }
  }

  return (
    <div className="security-actions">
      <button data-testid="data-export" type="button" onClick={() => void download()} disabled={state === "pending"}>
        {labels.download}
      </button>
      {state === "pending" && <span role="status">{labels.pending}</span>}
      {state === "failed" && <span role="alert">{labels.error}</span>}
    </div>
  );
}
