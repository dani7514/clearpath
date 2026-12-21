"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import SignInNeeded from "@/components/SignInNeeded";
import { ErrorNote, Icon } from "@/components/ui";
import { useAccount } from "@/lib/account";
import { getCountries, getMyShipments, type Country, type MyShipment } from "@/lib/api";

function when(value: string): string {
  return new Date(value).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

export default function MyShipments() {
  const account = useAccount();
  const signedIn = account.status === "signed-in";
  const [shipments, setShipments] = useState<MyShipment[] | null>(null);
  const [countries, setCountries] = useState<Record<string, Country>>({});
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!signedIn) return;
    let cancelled = false;
    getMyShipments().then(
      (list) => !cancelled && setShipments(list),
      (err: unknown) => !cancelled && setError(err instanceof Error ? err.message : "Could not load your shipments."),
    );
    getCountries()
      .then((list) => !cancelled && setCountries(Object.fromEntries(list.map((c) => [c.code, c]))))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [signedIn]);

  if (account.status === "signed-out") {
    return <SignInNeeded next="/shipments" text="Sign in to see the shipments you saved." />;
  }

  return (
    <div className="mx-auto w-full max-w-3xl px-4 py-10 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">My shipments</h1>
          <p className="mt-1 text-sm text-slate-600">Every shipment you start while signed in is saved here.</p>
        </div>
        <Link
          href="/shipment"
          className="inline-flex items-center gap-2 rounded-xl bg-emerald-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800"
        >
          <Icon.Plus className="h-4 w-4" />
          New shipment
        </Link>
      </div>

      {error && (
        <div className="mt-6">
          <ErrorNote>{error}</ErrorNote>
        </div>
      )}

      {shipments === null && !error ? (
        <div className="mt-6 space-y-3">
          {[0, 1, 2].map((i) => (
            <div key={i} className="h-20 animate-pulse rounded-2xl bg-slate-100" />
          ))}
        </div>
      ) : shipments && shipments.length === 0 ? (
        <div className="mt-8 rounded-2xl border border-dashed border-slate-300 p-10 text-center">
          <Icon.File className="mx-auto h-8 w-8 text-slate-400" />
          <p className="mt-3 font-medium text-slate-900">No shipments yet</p>
          <p className="mt-1 text-sm text-slate-600">Upload an invoice or type in your goods to start one.</p>
        </div>
      ) : (
        <ul className="mt-6 space-y-3">
          {shipments?.map((shipment) => (
            <li key={shipment.id}>
              <Link
                href={`/shipment?id=${shipment.id}`}
                className="flex items-center gap-4 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200 transition hover:ring-emerald-400"
              >
                <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-emerald-50 text-emerald-700">
                  <Icon.File className="h-5 w-5" />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium text-slate-900">
                    {shipment.reference || shipment.filename || "Shipment"}
                  </span>
                  <span className="block truncate text-sm text-slate-500">
                    {[
                      shipment.reference ? shipment.filename : null,
                      countries[shipment.destination]?.name ?? shipment.destination,
                      when(shipment.created_at),
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </span>
                </span>
                <Icon.Chevron className="h-4 w-4 shrink-0 -rotate-90 text-slate-400" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
