import { JobsPanel } from "@/components/jobs-panel";
import { currentLocale } from "@/components/site-shell";

export default async function JobsPage() {
  return <JobsPanel locale={await currentLocale()} mode="moderate" />;
}
