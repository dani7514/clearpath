"use client";

import Link from "next/link";

import { Icon } from "@/components/ui";
import { useAccount } from "@/lib/account";

/** "Start free trial" for visitors, "Start a shipment" once signed in. */
export default function StartButton({ className }: { className: string }) {
  const account = useAccount();
  const signedIn = account.status === "signed-in";
  return (
    <Link href={signedIn ? "/shipment" : "/signup?next=/shipment"} className={className}>
      {signedIn ? "Start a shipment" : "Start free trial"}
      <Icon.Chevron className="h-4 w-4 -rotate-90" />
    </Link>
  );
}
