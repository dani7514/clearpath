import type { Metadata } from "next";

import PasswordReset from "@/components/PasswordReset";

export const metadata: Metadata = { title: "Forgot password · ClearPath" };

export default function ForgotPasswordPage() {
  return <PasswordReset step="ask" />;
}
