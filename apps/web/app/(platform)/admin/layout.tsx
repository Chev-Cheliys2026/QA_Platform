import { notFound } from "next/navigation";
import type { ReactNode } from "react";

import { currentSession } from "@/lib/server-session";

export default async function AdminLayout({ children }: { children: ReactNode }) {
  if (!(await currentSession())?.is_staff) notFound();
  return children;
}
