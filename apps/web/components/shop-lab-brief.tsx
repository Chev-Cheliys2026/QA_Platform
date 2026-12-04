import Link from "next/link";

import { type Locale, translate } from "@/lib/i18n";

export function ShopLabBrief({ locale }: Readonly<{ locale: Locale }>) {
  const t = (key: Parameters<typeof translate>[1]) => translate(locale, key);
  return (
    <section className="lab-brief" aria-labelledby="shop-task-title">
      <h3 id="shop-task-title">{t("shopTask.title")}</h3>
      <p>{t("shopTask.context")}</p>
      <h4>{t("shopTask.requirements")}</h4>
      <ul>
        <li>{t("shopTask.catalog")}</li>
        <li>{t("shopTask.cart")}</li>
        <li>{t("shopTask.checkout")}</li>
      </ul>
      <h4>{t("shopTask.testData")}</h4>
      <p>{t("shopTask.fixtures")}</p>
      <h4>{t("shopTask.delivery")}</h4>
      <ol>
        <li>{t("shopTask.report")}</li>
        <li>{t("shopTask.evidence")}</li>
        <li>{t("shopTask.review")}</li>
      </ol>
      <p><Link href="/learn/wiki/requirements">{t("learn.requirements.title")}</Link></p>
      <p><Link href="/learn/wiki/bug-reports">{t("learn.bug-reports.title")}</Link></p>
    </section>
  );
}
