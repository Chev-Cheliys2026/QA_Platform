import { useQuery } from "@tanstack/react-query";

import { apiRequest } from "@/lib/api";
import type { Locale } from "@/lib/i18n";

export function useJobSkills(locale: Locale) {
  return useQuery({
    queryKey: ["jobs-taxonomy", locale],
    queryFn: () => apiRequest<{ skills: { slug: string; name: string }[] }>(`/skills?locale=${locale}`),
  });
}
