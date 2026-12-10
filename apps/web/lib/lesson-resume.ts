import { createHmac } from "node:crypto";
import { cookies, headers } from "next/headers";

import { moduleStages, type ModuleStage } from "@/lib/requirements-module";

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

const checkpointName = "qa_uz_requirements_module_v1";

function checkpointSignature(session: string, stage: ModuleStage) {
  return createHmac("sha256", session).update(`${checkpointName}:${stage}`).digest("base64url");
}

export async function requirementsCheckpoint(): Promise<ModuleStage> {
  const jar = await cookies();
  const session = jar.get("qa_uz_session")?.value;
  const [stage, signature] = jar.get(checkpointName)?.value.split(".") ?? [];
  const checkpoint = moduleStages.find((item) => item === stage);
  if (session && checkpoint && signature === checkpointSignature(session, checkpoint)) return checkpoint;
  return "lesson";
}

export async function advanceRequirementsCheckpoint(stage: ModuleStage) {
  if (moduleStages.indexOf(stage) <= moduleStages.indexOf(await requirementsCheckpoint())) return;
  const jar = await cookies();
  const session = jar.get("qa_uz_session")?.value;
  if (!session) return;
  jar.set(checkpointName, `${stage}.${checkpointSignature(session, stage)}`, {
    httpOnly: true, sameSite: "lax", path: "/",
    secure: (await headers()).get("x-forwarded-proto") === "https",
  });
}
