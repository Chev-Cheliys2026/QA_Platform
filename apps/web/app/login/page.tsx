import { redirect } from "next/navigation";

import { AuthPage } from "@/components/auth-page";
import { currentSession } from "@/lib/server-session";

export default async function LoginPage() {
  if (await currentSession()) redirect("/dashboard");
  return <AuthPage mode="login" />;
}
