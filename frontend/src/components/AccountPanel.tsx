"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import PlanPicker from "@/components/PlanPicker";
import SignInNeeded from "@/components/SignInNeeded";
import { Badge, Button, Icon } from "@/components/ui";
import { refreshAccount, signOut, useAccount } from "@/lib/account";

function day(value: string): string {
  return new Date(value).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
}

export default function AccountPanel() {
  const account = useAccount();
  const router = useRouter();
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void refreshAccount(true); // the plan may have changed since the last visit
  }, []);

  if (account.status === "loading") {
    return <div className="mx-auto mt-16 h-40 w-full max-w-2xl animate-pulse rounded-2xl bg-slate-100" />;
  }
  if (account.status === "signed-out") {
    return <SignInNeeded next="/account" text="Sign in to see your account and plan." />;
  }
  const { user } = account;
  const initial = (user.name || user.email).slice(0, 1).toUpperCase();
  const plan = {
    trial: { label: "Free trial", tone: "blue" as const },
    paid: { label: "Paid plan", tone: "green" as const },
    expired: { label: user.paid_until ? "Plan ended" : "Trial ended", tone: "amber" as const },
  }[user.plan];

  return (
    <div className="mx-auto w-full max-w-2xl space-y-6 px-4 py-10 sm:px-6">
      <div className="flex items-center gap-4">
        <span className="flex h-14 w-14 items-center justify-center rounded-full bg-emerald-700 text-xl font-semibold text-white">
          {initial}
        </span>
        <div className="min-w-0">
          <h1 className="truncate text-2xl font-semibold tracking-tight text-slate-900">{user.name || "Your account"}</h1>
          <p className="truncate text-sm text-slate-600">{user.email}</p>
        </div>
      </div>

      <section className="rounded-2xl bg-white p-6 shadow-sm ring-1 ring-slate-200">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-semibold text-slate-900">Plan</h2>
          <Badge tone={plan.tone}>{plan.label}</Badge>
        </div>
        {user.plan === "trial" && (
          <>
            <p className="mt-3 text-3xl font-semibold text-slate-900">
              {user.days_left} <span className="text-base font-medium text-slate-500">days left</span>
            </p>
            <p className="mt-1 text-sm text-slate-600">Your free trial ends on {day(user.trial_ends_at)}.</p>
          </>
        )}
        {user.plan === "paid" && user.paid_until && (
          <>
            <p className="mt-3 text-3xl font-semibold text-slate-900">
              {user.days_left} <span className="text-base font-medium text-slate-500">days left</span>
            </p>
            <p className="mt-1 text-sm text-slate-600">Your plan runs until {day(user.paid_until)}.</p>
          </>
        )}
        {user.plan === "expired" && (
          <p className="mt-3 text-sm text-slate-600">
            {user.paid_until ? `Your plan ended on ${day(user.paid_until)}.` : `Your free trial ended on ${day(user.trial_ends_at)}.`}{" "}
            Buy shipment credits or choose a plan below to keep creating shipments.
          </p>
        )}
      </section>

      {(user.credits ?? 0) > 0 && (
        <section className="flex items-center justify-between gap-3 rounded-2xl bg-white p-6 shadow-sm ring-1 ring-slate-200">
          <div>
            <h2 className="font-semibold text-slate-900">Shipment credits</h2>
            <p className="mt-1 text-sm text-slate-600">
              {user.plan === "expired"
                ? "Each new shipment uses one credit. Credits don't expire."
                : "Kept for later: they're only used when no trial or plan is running."}
            </p>
          </div>
          <p className="text-3xl font-semibold text-slate-900">{user.credits}</p>
        </section>
      )}

      <PlanPicker user={user} />

      <section className="rounded-2xl bg-white p-6 shadow-sm ring-1 ring-slate-200">
        <h2 className="font-semibold text-slate-900">Sign-in</h2>
        <ul className="mt-3 space-y-2 text-sm text-slate-700">
          <li className="flex items-center gap-2">
            <Icon.Check className={user.has_password ? "h-4 w-4 text-emerald-600" : "h-4 w-4 text-slate-300"} />
            Email and password {user.has_password ? "" : "(not set)"}
          </li>
          <li className="flex items-center gap-2">
            <Icon.Check className={user.has_google ? "h-4 w-4 text-emerald-600" : "h-4 w-4 text-slate-300"} />
            Google {user.has_google ? "" : "(not linked)"}
          </li>
        </ul>
        <p className="mt-3 text-xs text-slate-500">Member since {day(user.created_at)}.</p>
      </section>

      <div className="flex flex-wrap gap-3">
        <Link
          href="/shipments"
          className="inline-flex items-center gap-2 rounded-xl bg-emerald-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800"
        >
          <Icon.File className="h-4 w-4" />
          My shipments
        </Link>
        {user.is_admin && (
          <Link
            href="/admin"
            className="inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold text-slate-900 ring-1 ring-inset ring-slate-300 hover:bg-slate-50"
          >
            <Icon.Shield className="h-4 w-4" />
            Payments to check
          </Link>
        )}
        <Button
          variant="secondary"
          loading={busy}
          className="rounded-xl px-4 py-2.5"
          onClick={async () => {
            setBusy(true);
            await signOut();
            router.push("/");
          }}
        >
          Sign out
        </Button>
      </div>
    </div>
  );
}
