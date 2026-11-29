import { JobsPanel } from "@/components/jobs-panel";
import { currentLocale } from "@/components/site-shell";

export default async function OpportunitiesPage() {
  return <JobsPanel locale={await currentLocale()} mode="opportunities" />;
}
