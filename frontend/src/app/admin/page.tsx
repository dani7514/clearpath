import type { Metadata } from "next";

import AdminPayments from "@/components/AdminPayments";

export const metadata: Metadata = { title: "Payments to check · ClearPath", robots: { index: false } };

export default function AdminPage() {
  return <AdminPayments />;
}
