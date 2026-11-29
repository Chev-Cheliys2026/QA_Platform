import { ApplicationsPanel } from "@/components/applications-panel";
import { currentLocale } from "@/components/site-shell";

export default async function ApplicationsPage() {
  return <ApplicationsPanel locale={await currentLocale()} candidate={false} />;
}
