import { createHmac } from "node:crypto";
import { cookies, headers } from "next/headers";

const name = "qa_uz_requirements_started";

function marker(token: string) {
  return createHmac("sha256", token).update(name).digest("base64url");
}

export async function hasStartedRequirements() {
  const jar = await cookies();
  const session = jar.get("qa_uz_session")?.value;
  return Boolean(session && jar.get(name)?.value === marker(session));
}

export async function markRequirementsStarted() {
  const jar = await cookies();
  const session = jar.get("qa_uz_session")?.value;
  if (!session) return;
  const value = marker(session);
  if (jar.get(name)?.value === value) return;
  jar.set(name, value, {
    httpOnly: true, sameSite: "lax", path: "/",
    secure: (await headers()).get("x-forwarded-proto") === "https",
  });
}
