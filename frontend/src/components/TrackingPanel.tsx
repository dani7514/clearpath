"use client";

import { useEffect, useRef, useState } from "react";

import { Badge, Button, cx, Icon } from "@/components/ui";
import {
  addTrackingNumber,
  getTrackingCarriers,
  refreshTracking,
  removeTrackingNumber,
  setProcessMode,
  type EstimateOptions,
  type LiveStatus,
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

const DONE_STATUSES = ["DELIVERED", "DISCHARGED", "LANDED", "ARRIVED"];

function when(value: string | null): string {
  if (!value) return "";
  return new Date(value).toLocaleString("en-GB", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function day(value: string | null): string {
  return value ? new Date(value).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "";
}

/** The carrier's status for one number, and its events as a timeline. */
function LiveDetails({ live, carrier, open, onToggle }: { live: LiveStatus; carrier: string | null; open: boolean; onToggle: () => void }) {
  const waiting = (live.status === "NEW" || live.status === "INPROGRESS") && live.events.length === 0 && !live.error;
  const tone = live.status === "UNTRACKED" ? "red" : DONE_STATUSES.includes(live.status) ? "green" : "blue";
  return (
    <div className="basis-full rounded-lg bg-slate-50 px-3 py-2 text-xs">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <Badge tone={tone}>{live.status_label}</Badge>
        {(live.origin || live.destination) && (
          <span className="text-slate-700">
            {live.origin ?? "?"} → {live.destination ?? "?"}
          </span>
        )}
        {live.eta && <span className="text-slate-700">ETA {day(live.eta)}</span>}
        {live.events.length > 0 && (
          <button type="button" onClick={onToggle} className="ml-auto inline-flex items-center gap-1 text-sky-700 hover:underline">
            {open ? "Hide" : "Show"} {live.events.length} events
            <Icon.Chevron className={cx("h-3 w-3 transition", open && "rotate-180")} />
          </button>
        )}
      </div>
      {live.error && <p className="mt-1 text-amber-800">{live.error}</p>}
      {waiting && (
        <p className="mt-1 text-slate-600">
          {live.provider} is getting the data from {carrier ?? "the carrier"}. The route, arrival date and events appear
          here once it has them, usually within a few hours; press Refresh to check again.
        </p>
      )}
      {open && (
        <ol className="mt-2 space-y-1.5 border-l border-slate-200 pl-3">
          {live.events.map((event, index) => (
            <li key={index} className="relative">
              <span
                className={cx(
                  "absolute -left-[17px] top-1 h-2 w-2 rounded-full",
                  event.actual ? "bg-emerald-600" : "bg-white ring-1 ring-slate-400",
                )}
              />
              <span className={event.actual ? "text-slate-900" : "text-slate-500"}>
                {event.label}
                {event.place && ` · ${event.place}`}
              </span>
              <span className="block text-slate-500">
                {when(event.at)}
                {!event.actual && " (estimated)"}
                {event.transport && ` · ${event.transport}`}
              </span>
            </li>
          ))}
        </ol>
      )}
      <p className="mt-1 text-slate-400">
        From {live.provider}
        {live.checked_at && `, checked ${when(live.checked_at)}`}
      </p>
    </div>
  );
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
  const [timeline, setTimeline] = useState<string | null>(null);
  const needCarrier = process.tracking.some((tracked) => !tracked.carrier_id);

  // Once per shipment: bring the live status up to date (the API reads again only when it is stale).
  const refreshed = useRef<string | null>(null);
  const shouldRefresh = process.live_tracking && process.tracking.length > 0;
  useEffect(() => {
    if (!shouldRefresh || refreshed.current === documentId) return;
    refreshed.current = documentId;
    let cancelled = false;
    refreshTracking(shipmentId, documentId, options)
      .then((next) => !cancelled && onChange(next))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [shouldRefresh, shipmentId, documentId, options, onChange]);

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
      <div className="flex items-start justify-between gap-2">
        <h3 className="text-sm font-medium text-slate-900">Track your shipment</h3>
        {process.live_tracking && process.tracking.some((tracked) => tracked.live) && (
          <Button
            size="sm"
            variant="ghost"
            loading={busy === "refresh"}
            icon={<Icon.Undo className="h-3.5 w-3.5" />}
            onClick={() => run("refresh", () => refreshTracking(shipmentId, documentId, options, true))}
          >
            Refresh
          </Button>
        )}
      </div>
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
              {tracked.carrier_url && !process.live_tracking && (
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
              {tracked.live ? (
                <LiveDetails
                  live={tracked.live}
                  carrier={tracked.carrier_name}
                  open={timeline === tracked.number}
                  onToggle={() => setTimeline(timeline === tracked.number ? null : tracked.number)}
                />
              ) : (
                process.live_tracking && (
                  <p className="basis-full text-xs text-slate-500">
                    {tracked.kind === "bill_of_lading" && !tracked.carrier_id
                      ? "Pick the carrier to see this bill of lading's status here."
                      : "No live status for this number: a shipment can follow at most 3 numbers live."}
                  </p>
                )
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
        {process.live_tracking
          ? "The status is shown here, from ShipsGo, and checked again every few hours. A bill of lading is followed once its carrier is known."
          : "ClearPath checks the number and opens the carrier's own tracking page; it does not fetch the status itself yet."}
      </p>
    </div>
  );
}
