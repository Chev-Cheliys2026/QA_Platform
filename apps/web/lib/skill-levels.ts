export const skillLevels = ["beginner", "intermediate", "advanced"] as const;
export type SkillLevel = (typeof skillLevels)[number];

export function isSkillLevel(value: string): value is SkillLevel {
  return skillLevels.some((level) => level === value);
}
