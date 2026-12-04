import type { SkillLevel } from "@/lib/skill-levels";

export type LabUnlockRule = {
  minimum_level: number | null;
  skill_slug: string | null;
  confirmed_level: SkillLevel | null;
};

export type LabCatalogEntry = {
  id: string;
  slug: string;
  title_key: string;
  version: string;
  build: string;
  is_training: boolean;
  difficulty: SkillLevel;
  locked: boolean;
  unlock_rule: LabUnlockRule | null;
};

export const labCatalogKey = ["labs"];
