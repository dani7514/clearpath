import type { Metadata } from "next";

import PasswordReset from "@/components/PasswordReset";

export const metadata: Metadata = { title: "Choose a new password · ClearPath", robots: { index: false } };

export default function ResetPasswordPage() {
  return <PasswordReset step="choose" />;
}
