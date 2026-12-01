import { redirect } from "next/navigation";
import type { ReactNode } from "react";

import { currentSession } from "@/lib/server-session";

export default async function PlatformLayout({ children }: { children: ReactNode }) {
  if (!(await currentSession())) redirect("/login");
  return children;
}
