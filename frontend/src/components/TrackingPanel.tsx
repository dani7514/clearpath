"use client";

import { useEffect, useState } from "react";

import { Badge, Button, Icon } from "@/components/ui";
import {
  addTrackingNumber,
  getTrackingCarriers,
  removeTrackingNumber,
  setProcessMode,
  type EstimateOptions,
  type ShippingProcess,
  type TrackedNumber,
  type TrackingCarrier,
  type TransportMode,
} from "@/lib/api";

const input =
  "rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-emerald-600 focus:outline-none";

/** The transport mode a number points to, when it is clear. */
function modeOf(tracked: TrackedNumber): TransportMode | null {
  if (tracked.kind === "awb") return "air";
  if (tracked.kind === "container") return "sea";
  return tracked.carrier_mode;
}

interface Props {
  shipmentId: string;
  documentId: string;
  options: EstimateOptions;
  process: ShippingProcess;
  onChange: (process: ShippingProcess) => void;
}

export default function TrackingPanel({ shipmentId, documentId, options, process, onChange }: Props) {
  const [number, setNumber] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState<string | null>(null);
  const [carriers, setCarriers] = useState<TrackingCarrier[]>([]);
  const needCarrier = process.tracking.some((tracked) => !tracked.carrier_id);

  useEffect(() => {
    if (!needCarrier || carriers.length) return;
    let cancelled = false;
    getTrackingCarriers()
      .then((list) => !cancelled && setCarriers(list))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [needCarrier, carriers.length]);

  async function run(key: string, action: () => Promise<ShippingProcess>): Promise<boolean> {
    setBusy(key);
    setError(null);
    try {
      onChange(await action());
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save.");
      return false;
    } finally {
      setBusy(null);
    }
  }

  async function add() {
    if (!number.trim()) return;
    if (await run("add", () => addTrackingNumber(shipmentId, documentId, number, null, options))) setNumber("");
  }

  const odd = process.tracking.find((tracked) => {
    const mode = modeOf(tracked);
    return mode !== null && mode !== process.mode;
  });
  const mismatch = odd ? modeOf(odd) : null;

  return (
    <div className="mb-6 rounded-xl bg-slate-50 p-4 ring-1 ring-inset ring-slate-200">
      <h3 className="text-sm font-medium text-slate-900">Track your shipment</h3>
      <p className="mt-0.5 text-xs text-slate-500">
        Enter the number the carrier or forwarder gave you: air waybill, container or bill of lading number.
      </p>

      <form
        className="mt-3 flex flex-wrap gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          add();
        }}
      >
        <input
          value={number}
          onChange={(e) => setNumber(e.target.value)}
          placeholder="e.g. 071-12345675 or MSCU1234566"
          aria-label="Tracking number"
          maxLength={40}
          className={`${input} min-w-0 flex-1 font-mono`}
        />
        <Button type="submit" size="sm" loading={busy === "add"} icon={<Icon.Plus className="h-3.5 w-3.5" />}>
          Add
        </Button>
      </form>
      {error && <p className="mt-2 text-sm text-red-700">{error}</p>}

      {process.tracking.length > 0 && (
        <ul className="mt-3 divide-y divide-slate-200 rounded-lg bg-white ring-1 ring-slate-200">
          {process.tracking.map((tracked) => (
            <li key={tracked.number} className="flex flex-wrap items-center gap-x-3 gap-y-2 px-3 py-2.5">
              <span className="min-w-0 flex-1">
                <span className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-sm text-slate-900">{tracked.number}</span>
                  <Badge>{tracked.kind_label}</Badge>
                </span>
                {tracked.carrier_name ? (
                  <span className="mt-0.5 block text-xs text-slate-500">{tracked.carrier_name}</span>
                ) : (
                  <select
                    aria-label={`Carrier for ${tracked.number}`}
                    value=""
                    disabled={busy !== null}
                    onChange={(e) =>
                      e.target.value &&
                      run(tracked.number, () =>
                        addTrackingNumber(shipmentId, documentId, tracked.number, e.target.value, options),
                      )
                    }
                    className={`${input} mt-1 py-1 text-xs`}
                  >
                    <option value="">Which carrier issued it?</option>
                    {carriers.map((carrier) => (
                      <option key={carrier.id} value={carrier.id}>
                        {carrier.name}
                      </option>
                    ))}
                  </select>
                )}
              </span>
              {tracked.carrier_url && (
                <a
                  href={tracked.carrier_url}
                  target="_blank"
                  rel="noreferrer"
                  onClick={() => {
                    navigator.clipboard?.writeText(tracked.number).then(
                      () => setCopied(tracked.number),
                      () => undefined,
                    );
                  }}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-white px-2.5 py-1.5 text-sm font-medium text-slate-700 ring-1 ring-inset ring-slate-300 hover:bg-slate-50"
                  title={`Copies the number and opens ${tracked.carrier_name}'s site`}
                >
                  <Icon.External className="h-3.5 w-3.5" />
                  Track
                </a>
              )}
              <button
                type="button"
                onClick={() => run(tracked.number, () => removeTrackingNumber(shipmentId, documentId, tracked.number, options))}
                disabled={busy !== null}
                className="rounded-md px-1.5 py-1 text-slate-400 hover:bg-slate-100 hover:text-red-600"
                title="Remove this number"
                aria-label={`Remove ${tracked.number}`}
              >
                ×
              </button>
              {copied === tracked.number && (
                <span className="basis-full text-xs text-emerald-700">
                  Number copied: paste it into the tracking box on {tracked.carrier_name}&apos;s page.
                </span>
              )}
            </li>
          ))}
        </ul>
      )}

      {mismatch && (
        <p className="mt-3 flex flex-wrap items-center gap-2 text-sm text-amber-900">
          <Icon.Info className="h-4 w-4 shrink-0" />
          {odd?.number} is {mismatch} cargo, but the process shows {process.mode}.
          <Button
            size="sm"
            variant="secondary"
            loading={busy === "mode"}
            onClick={() => run("mode", () => setProcessMode(shipmentId, documentId, mismatch, options))}
          >
            Switch to {mismatch}
          </Button>
        </p>
      )}

      <p className="mt-3 text-xs text-slate-500">
        ClearPath checks the number and opens the carrier&apos;s own tracking page; it does not fetch the status itself
        yet.
      </p>
    </div>
  );
}
