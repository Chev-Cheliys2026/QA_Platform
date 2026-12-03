import { EmployerAssignmentDetail } from "@/components/employer-tasks";
import { currentLocale } from "@/components/site-shell";

export default async function EmployerAssignmentPage({ params }: {
  params: Promise<{ assignmentId: string }>;
}) {
  const [{ assignmentId }, locale] = await Promise.all([params, currentLocale()]);
  return <EmployerAssignmentDetail id={assignmentId} locale={locale} />;
}
