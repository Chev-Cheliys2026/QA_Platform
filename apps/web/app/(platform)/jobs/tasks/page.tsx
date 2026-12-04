import { EmployerTasks } from "@/components/employer-tasks";
import { currentLocale } from "@/components/site-shell";
import { currentSession } from "@/lib/server-session";

export default async function EmployerTasksPage() {
  const [locale, session] = await Promise.all([currentLocale(), currentSession()]);
  return <EmployerTasks locale={locale} employer={Boolean(session?.is_employer)} />;
}
