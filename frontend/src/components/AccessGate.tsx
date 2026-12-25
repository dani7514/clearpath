"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import { Icon } from "@/components/ui";
import { useAccount } from "@/lib/account";

const PERKS = [
  "Invoice reading and HS codes",
  "Duties and taxes, line by line",
  "Permits, documents and the clearance steps",
  "Live shipment tracking",
];

/** The shipment tool and tracking need an account with a running trial or plan. */
export default function AccessGate({ next, what, children }: { next: string; what: string; children: ReactNode }) {
  const account = useAccount();

  if (account.status === "loading") {
    return <div className="mx-auto mt-12 h-64 w-full max-w-xl animate-pulse rounded-2xl bg-slate-100" />;
  }

  if (account.status === "signed-in" && account.user.plan !== "expired") return <>{children}</>;
  if (account.status === "signed-in" && (account.user.credits ?? 0) > 0) {
    const left = account.user.credits ?? 0;
    return (
      <>
        <div className="mx-auto mt-4 flex w-full max-w-5xl items-center gap-2 px-4 text-sm text-slate-600 sm:px-6">
          <Icon.Info className="h-4 w-4 shrink-0 text-emerald-700" />
          <span>
            Pay per use: a new shipment uses 1 credit once its goods are read. You have{" "}
            <span className="font-semibold text-slate-900">
              {left} credit{left === 1 ? "" : "s"}
            </span>{" "}
            left.{" "}
            <Link href="/account/#plans" className="font-medium text-emerald-700 hover:underline">
              Buy more
            </Link>
          </span>
        </div>
        {children}
      </>
    );
  }

  const ended = account.status === "signed-in";
  return (
    <div className="mx-auto w-full max-w-xl px-4 py-10 sm:py-16">
      <div className="rounded-3xl bg-white p-6 text-center shadow-sm ring-1 ring-slate-200 sm:p-10">
        <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-700 text-white">
          {ended ? <Icon.Alert className="h-7 w-7" /> : <Icon.Logo className="h-7 w-7" />}
        </span>
        <h1 className="mt-5 text-2xl font-semibold tracking-tight text-slate-900">
          {ended ? "Your free time has ended" : `Create your free account to ${what}`}
        </h1>
        <p className="mx-auto mt-2 max-w-sm text-sm text-slate-600">
          {ended
            ? "Pay per shipment, or choose a monthly or yearly plan. Pay with Telebirr. Your saved shipments stay in your account."
            : "Everything is free for 14 days. No card needed."}
        </p>

        {!ended && (
          <ul className="mx-auto mt-6 max-w-xs space-y-2 text-left text-sm text-slate-700">
            {PERKS.map((perk) => (
              <li key={perk} className="flex items-center gap-2">
                <Icon.Check className="h-4 w-4 shrink-0 text-emerald-600" />
                {perk}
              </li>
            ))}
          </ul>
        )}

        <div className="mt-8 flex flex-col gap-3 sm:flex-row sm:justify-center">
          {ended ? (
            <Link
              href="/account/#plans"
              className="rounded-xl bg-emerald-700 px-5 py-3 text-sm font-semibold text-white hover:bg-emerald-800"
            >
              Buy credits or a plan
            </Link>
          ) : (
            <>
              <Link
                href={`/signup?next=${encodeURIComponent(next)}`}
                className="rounded-xl bg-emerald-700 px-5 py-3 text-sm font-semibold text-white hover:bg-emerald-800"
              >
                Start free trial
              </Link>
              <Link
                href={`/signin?next=${encodeURIComponent(next)}`}
                className="rounded-xl px-5 py-3 text-sm font-semibold text-slate-900 ring-1 ring-inset ring-slate-300 hover:bg-slate-50"
              >
                I have an account
              </Link>
            </>
          )}
        </div>
      </div>
      <p className="mt-6 text-center text-sm text-slate-500">
        Just looking up a code?{" "}
        <Link href="/tariff" className="font-medium text-emerald-700 hover:underline">
          Tariff lookup
        </Link>{" "}
        is open to everyone.
      </p>
    </div>
  );
}
