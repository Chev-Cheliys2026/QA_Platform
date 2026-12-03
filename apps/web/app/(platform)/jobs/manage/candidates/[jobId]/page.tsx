import { CandidateMatchingPanel } from "@/components/candidate-matching";
import { currentLocale } from "@/components/site-shell";

export default async function CandidateMatchingPage({ params }: { params: Promise<{ jobId: string }> }) {
  const [{ jobId }, locale] = await Promise.all([params, currentLocale()]);
  return <CandidateMatchingPanel locale={locale} jobId={jobId} />;
}
