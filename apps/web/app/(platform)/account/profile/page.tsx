import Link from "next/link";

import { DataDeletionRequest } from "@/components/data-deletion-request";
import { DataExportButton } from "@/components/data-export-button";
import { PlatformPageHeader } from "@/components/platform-page-header";
import { ProfilePanel } from "@/components/profile-panel";
import { currentLocale } from "@/components/site-shell";
import { type MessageKey, translate } from "@/lib/i18n";

const keys = [
  "loading", "error", "details", "language", "uz", "ru", "en", "displayName", "city", "goal", "firstJob", "upskill",
  "automation", "leadership", "hiring", "experience", "workFormats", "remote", "hybrid",
  "onsite", "hours", "openToOffers", "save", "visibility", "mode", "private", "link",
  "employers", "public", "publicId", "grants", "organizationId", "purpose", "expiresAt",
  "contactAccess", "createGrant", "revoked", "active", "revoke", "success",
] as const;

export default async function ProfilePage() {
  const locale = await currentLocale();
  const labels = Object.fromEntries(keys.map((key) => [key, translate(locale, `profile.${key}` as MessageKey)]));
  return <main className="page candidate-page"><PlatformPageHeader locale={locale} title={translate(locale, "profile.title")}
    description={translate(locale, "profile.body")} /><p><Link href="/account/notifications">{translate(locale, "notifications.title")}</Link></p><DataExportButton labels={{
    download: translate(locale, "dataExport.download"),
    pending: translate(locale, "dataExport.pending"),
    error: translate(locale, "dataExport.error"),
  }} /><ProfilePanel labels={{ ...labels, taskGrant: translate(locale, "tasks.grant") }} /><DataDeletionRequest labels={{
    title: translate(locale, "dataDeletion.title"),
    request: translate(locale, "dataDeletion.request"),
    confirm: translate(locale, "dataDeletion.confirm"),
    received: translate(locale, "dataDeletion.received"),
    loading: translate(locale, "account.loading"),
    error: translate(locale, "account.error"),
    retry: translate(locale, "assessment.retry"),
  }} /></main>;
}
