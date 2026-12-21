import type { Metadata } from "next";

import AccountPanel from "@/components/AccountPanel";

export const metadata: Metadata = { title: "Your account · ClearPath" };

export default function AccountPage() {
  return <AccountPanel />;
}
