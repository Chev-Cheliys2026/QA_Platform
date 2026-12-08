"use server";

import { currentLocale } from "@/components/site-shell";
import {
  advanceRequirementsCheckpoint, markRequirementsStarted, requirementsCheckpoint,
} from "@/lib/lesson-resume";
import { checkRequirementsExercise, requirementsPracticeExample } from "@/lib/requirements-module.server";
import { moduleStages, type ModuleFeedback } from "@/lib/requirements-module";
import { currentSession } from "@/lib/server-session";

export async function rememberRequirementsVisit() {
  if (await currentSession()) await markRequirementsStarted();
}

export async function submitRequirementsStep(stage: string, choice: string): Promise<ModuleFeedback> {
  if (!await currentSession()) return { status: "signIn" };
  const current = moduleStages.find((item) => item === stage);
  const checkpoint = await requirementsCheckpoint();
  if (!current || current === "ready" || moduleStages.indexOf(current) > moduleStages.indexOf(checkpoint)) {
    return { status: "invalid" };
  }

  const locale = await currentLocale();
  if (current === "retrieval" || current === "trainer") {
    if (typeof choice !== "string") return { status: "invalid" };
    const result = checkRequirementsExercise(current, choice, locale);
    if (!result) return { status: "invalid" };
    if (!result.accepted) return { status: "retry", message: result.message };
    const next = current === "retrieval" ? "trainer" : "practice";
    await advanceRequirementsCheckpoint(next);
    return { status: "advance", next, message: result.message };
  }

  if (choice !== "") return { status: "invalid" };
  const next = current === "lesson" ? "retrieval" : "ready";
  await advanceRequirementsCheckpoint(next);
  return { status: "advance", next, message: current === "practice" ? requirementsPracticeExample(locale) : undefined };
}
