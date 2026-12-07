import Link from "next/link";
import type { ReactNode } from "react";

import { translate, type Locale, type MessageKey } from "@/lib/i18n";

export function PlatformPageHeader({ locale, title, description, parent, children }: {
  locale: Locale;
  title: string;
  description?: string;
  parent?: { href: string; label: MessageKey };
  children?: ReactNode;
}) {
  return (
    <header className="platform-page-header">
      {parent && (
        <nav aria-label={translate(locale, "shell.breadcrumbs")} className="platform-breadcrumbs">
          <ol>
            <li><Link href={parent.href}>{translate(locale, parent.label)}</Link></li>
            <li aria-current="page">{title}</li>
          </ol>
        </nav>
      )}
      <h1>{title}</h1>
      {description && <p className="lede">{description}</p>}
      {children}
    </header>
  );
}
