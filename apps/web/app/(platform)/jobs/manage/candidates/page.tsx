import { MatchingJobs } from "@/components/candidate-matching";
import { currentLocale } from "@/components/site-shell";

export default async function MatchingJobsPage() {
  return <MatchingJobs locale={await currentLocale()} />;
}
