const API_BASE = "/api/v1";

export type ApiProblem = { code?: string; detail?: string };

export class ApiRequestError extends Error {
  readonly retryAt?: number;

  constructor(message: string, readonly status: number, retryAfter: string | null) {
    super(message);
    if (status === 429 && retryAfter) {
      const time = /^\d+$/.test(retryAfter)
        ? Date.now() + Number(retryAfter) * 1000
        : Date.parse(retryAfter);
      if (Number.isFinite(time)) this.retryAt = time;
    }
  }
}

function cookie(name: string): string | undefined {
  return document.cookie
    .split(";")
    .map((part) => part.trim())
    .find((part) => part.startsWith(`${name}=`))
    ?.slice(name.length + 1);
}

async function ensureCsrf(): Promise<string> {
  await fetch(`${API_BASE}/auth/csrf`, { credentials: "include" });
  const token = cookie("csrftoken");
  if (!token) throw new Error("csrf_unavailable");
  return decodeURIComponent(token);
}

export async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.method && !["GET", "HEAD"].includes(init.method)) {
    headers.set("X-CSRFToken", await ensureCsrf());
  }
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    credentials: "include",
  });
  if (response.status === 204) return undefined as T;
  const payload = (await response.json()) as T | ApiProblem;
  if (!response.ok) {
    const problem = payload as ApiProblem;
    throw new ApiRequestError(problem.code ?? "request_failed", response.status, response.headers.get("Retry-After"));
  }
  return payload as T;
}

export function fragmentToken(hash: string): string | undefined {
  if (!hash.startsWith("#")) return undefined;
  const params = new URLSearchParams(hash.slice(1));
  return params.get("token") ?? undefined;
}
