import type { NextRequest } from "next/server";

const API_TARGET = process.env.API_INTERNAL_BASE_URL ?? "http://localhost:8000/api/v1";

async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  const target = new URL(`${API_TARGET}/${path.join("/")}`);
  target.search = request.nextUrl.search;
  const headers = new Headers(request.headers);
  headers.delete("host");
  headers.delete("content-length");
  let body: ArrayBuffer | undefined;
  if (!["GET", "HEAD"].includes(request.method)) {
    const limitedUpload = request.method === "POST" &&
      path.length === 3 && path[0] === "orgs" && path[2] === "documents";
    if (limitedUpload && request.body) {
      const limit = 2 * 1024 * 1024 + 64 * 1024;
      const reader = request.body.getReader();
      const buffer = new Uint8Array(limit);
      let offset = 0;
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        if (offset + value.length > limit) {
          await reader.cancel();
          return Response.json({ code: "validation_failed" }, { status: 413 });
        }
        buffer.set(value, offset);
        offset += value.length;
      }
      body = buffer.buffer.slice(0, offset);
    } else {
      body = await request.arrayBuffer();
    }
  }
  const response = await fetch(target, {
    method: request.method,
    headers,
    body,
    redirect: "manual",
  });
  return new Response(response.body, {
    status: response.status,
    headers: response.headers,
  });
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
