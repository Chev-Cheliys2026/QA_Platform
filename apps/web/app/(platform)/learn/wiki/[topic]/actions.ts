"use server";

import { markRequirementsStarted } from "@/lib/lesson-resume";
import { currentSession } from "@/lib/server-session";

export async function rememberRequirementsVisit() {
  if (await currentSession()) await markRequirementsStarted();
}
