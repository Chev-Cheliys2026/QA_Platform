import { cookies } from "next/headers";
import { cache } from "react";

type SessionRole = {
  is_employer: boolean;
  is_reviewer: boolean;
  is_staff: boolean;
};

export const currentSession = cache(async (): Promise<SessionRole | null> => {
  const token = (await cookies()).get("qa_uz_session");
  if (!token) return null;
  const target = process.env.API_INTERNAL_BASE_URL ?? "http://localhost:8000/api/v1";
  const response = await fetch(`${target}/auth/me`, {
    cache: "no-store",
    headers: { cookie: `${token.name}=${encodeURIComponent(token.value)}` },
  });
  if (response.status === 401 || response.status === 403) return null;
  if (!response.ok) throw new Error("Session lookup failed");
  return response.json() as Promise<SessionRole>;
});
