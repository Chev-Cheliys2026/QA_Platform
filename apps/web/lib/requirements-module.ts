export const moduleStages = ["lesson", "retrieval", "trainer", "practice", "ready"] as const;
export type ModuleStage = (typeof moduleStages)[number];
export type ExerciseStage = "retrieval" | "trainer";

export type ModuleFeedback =
  | { status: "advance"; next: ModuleStage; message?: string }
  | { status: "retry"; message: string }
  | { status: "invalid" | "signIn" };
