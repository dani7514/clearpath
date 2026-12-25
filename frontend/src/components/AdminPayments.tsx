"use client";

import { useCallback, useEffect, useState } from "react";

import SignInNeeded from "@/components/SignInNeeded";
import { Badge, Icon } from "@/components/ui";
import { useAccount } from "@/lib/account";
import { decideTelebirr, getAdminTelebirr, type TelebirrPayment } from "@/lib/api";

function when(value: string): string {
  return new Date(value).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

const TONE = { paid: "green", review: "amber", rejected: "red" } as const;

/** Telebirr payments: the ones the receipt check couldn't confirm wait here for the admin. */
export default function AdminPayments() {
  const account = useAccount();
  const [rows, setRows] = useState<TelebirrPayment[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<number | null>(null);

  const load = useCallback(() => {
    getAdminTelebirr()
      .then(setRows)
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load the payments"));
  }, []);

  const signedIn = account.status === "signed-in";
  useEffect(() => {
    if (signedIn) load();
  }, [signedIn, load]);

  if (account.status === "loading") return <div className="mx-auto mt-16 h-40 w-full max-w-3xl animate-pulse rounded-2xl bg-slate-100" />;
  if (account.status === "signed-out") return <SignInNeeded next="/admin" text="Sign in with the admin account." />;

  async function decide(id: number, approve: boolean) {
    setBusy(id);
    setError(null);
    try {
      await decideTelebirr(id, approve);
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the decision");
    } finally {
      setBusy(null);
    }
  }

  const waiting = rows?.filter((r) => r.status === "review") ?? [];
  const done = rows?.filter((r) => r.status !== "review") ?? [];

  return (
    <div className="mx-auto w-full max-w-3xl space-y-6 px-4 py-10 sm:px-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Telebirr payments</h1>
        <p className="mt-1 text-sm text-slate-600">
          Check each waiting payment against the Telebirr SMS or app history, then approve or reject it.
        </p>
      </div>
      {error && (
        <p className="flex items-center gap-2 rounded-xl bg-red-50 p-3 text-sm text-red-800 ring-1 ring-inset ring-red-200">
          <Icon.Alert className="h-4 w-4 shrink-0" />
          {error}
        </p>
      )}
      {!rows && !error && <div className="h-40 animate-pulse rounded-2xl bg-slate-100" />}

      {rows && (
        <section className="space-y-3">
          <h2 className="font-semibold text-slate-900">Waiting for you ({waiting.length})</h2>
          {waiting.length === 0 && <p className="text-sm text-slate-500">Nothing to check.</p>}
          {waiting.map((r) => (
            <div key={r.id} className="rounded-2xl bg-white p-5 shadow-sm ring-1 ring-slate-200">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="font-mono text-lg font-semibold tracking-wide text-slate-900">{r.receipt_no}</p>
                <Badge tone="amber">Check</Badge>
              </div>
              <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1 text-sm sm:grid-cols-4">
                <dt className="text-slate-500">Account</dt>
                <dd className="truncate text-slate-900 sm:col-span-3">{r.email}</dd>
                <dt className="text-slate-500">Plan</dt>
                <dd className="text-slate-900 sm:col-span-3">
                  {r.plan}, {Number(r.amount).toLocaleString()} ETB
                </dd>
                {r.payer_name && (
                  <>
                    <dt className="text-slate-500">Payer</dt>
                    <dd className="text-slate-900 sm:col-span-3">
                      {r.payer_name}
                      {r.paid_amount && `, paid ${Number(r.paid_amount).toLocaleString()} ETB`}
                    </dd>
                  </>
                )}
                <dt className="text-slate-500">Sent</dt>
                <dd className="text-slate-900 sm:col-span-3">{when(r.created_at)}</dd>
                <dt className="text-slate-500">Why</dt>
                <dd className="text-slate-900 sm:col-span-3">{r.note}</dd>
              </dl>
              <div className="mt-4 flex gap-2">
                <button
                  disabled={busy !== null}
                  onClick={() => decide(r.id, true)}
                  className="rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
                >
                  Approve
                </button>
                <button
                  disabled={busy !== null}
                  onClick={() => decide(r.id, false)}
                  className="rounded-xl px-4 py-2 text-sm font-semibold text-slate-900 ring-1 ring-inset ring-slate-300 hover:bg-slate-50 disabled:opacity-50"
                >
                  Reject
                </button>
              </div>
            </div>
          ))}
        </section>
      )}

      {done.length > 0 && (
        <section className="rounded-2xl bg-white p-5 shadow-sm ring-1 ring-slate-200">
          <h2 className="font-semibold text-slate-900">Done</h2>
          <ul className="mt-3 divide-y divide-slate-100 text-sm">
            {done.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <span className="font-mono text-slate-900">{r.receipt_no}</span>
                <span className="min-w-0 flex-1 truncate text-slate-600">
                  {r.email} · {r.plan} · {when(r.created_at)}
                </span>
                <Badge tone={TONE[r.status]}>{r.status}</Badge>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
