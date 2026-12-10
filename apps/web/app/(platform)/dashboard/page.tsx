import { cookies } from "next/headers";

import { CandidateWorkspace, FirstPracticePanel, LearningProgressPanel } from "@/components/learning-progress";
import { PlatformPageHeader } from "@/components/platform-page-header";
import { currentLocale } from "@/components/site-shell";
import { bookingDemoCompleted, bookingDemoCookie } from "@/lib/booking-demo";
import { translate } from "@/lib/i18n";
import { hasStartedRequirements } from "@/lib/lesson-resume";

export default async function DashboardPage() {
  const [locale, cookieStore, startedRequirements] = await Promise.all([
    currentLocale(), cookies(), hasStartedRequirements(),
  ]);
  const fromBookingDemo = cookieStore.get(bookingDemoCookie)?.value === bookingDemoCompleted;
  return (
    <main className="page journey-dashboard">
      <PlatformPageHeader locale={locale} title={translate(locale, "shell.today")} />
      <FirstPracticePanel locale={locale} fromBookingDemo={fromBookingDemo} startedRequirements={startedRequirements} />
      <CandidateWorkspace locale={locale} />
      <LearningProgressPanel locale={locale} />
    </main>
  );
}
