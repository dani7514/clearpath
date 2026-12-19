"use client";

import { useEffect, useEffectEvent, useRef, useState } from "react";

import { Badge, Button, cx, Icon } from "@/components/ui";
import { getTrackingCarriers, type LiveStatus, type TrackedNumber, type TrackingCarrier, type TransportMode } from "@/lib/api";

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

/** The journey in four steps, and how far each status has got. */
const JOURNEY: Record<"sea" | "air", { steps: string[]; reached: Record<string, number> }> = {
  sea: {
    steps: ["Booked", "At sea", "Arrived", "Delivered"],
    reached: { BOOKED: 0, LOADED: 0, SAILING: 1, ARRIVED: 2, DISCHARGED: 2, DELIVERED: 3 },
  },
  air: {
    steps: ["Booked", "In the air", "Landed", "Delivered"],
    reached: { BOOKED: 0, EN_ROUTE: 1, LANDED: 2, DELIVERED: 3 },
  },
};

const STATUS_HELP: Record<string, string> = {
  BOOKED: "The carrier has the booking. The goods have not left yet.",
  LOADED: "The container is loaded on the vessel and will sail soon.",
  SAILING: "The goods are on their way.",
  EN_ROUTE: "The goods are on their way.",
  ARRIVED: "The goods have reached the port of destination.",
  DISCHARGED: "The container is off the vessel at the port of destination.",
  LANDED: "The goods have landed at the destination airport.",
  DELIVERED: "The carrier has delivered the goods.",
  UNTRACKED: "The carrier has no active trip for this number. Check the number with your supplier or forwarder.",
};

function daysUntil(value: string): number {
  const ms = new Date(value).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0);
  return Math.round(ms / 86_400_000);
}

function Journey({ live, mode }: { live: LiveStatus; mode: "sea" | "air" }) {
  const { steps, reached } = JOURNEY[mode];
  const at = reached[live.status] ?? -1;
  return (
    <ol className="grid grid-cols-4 gap-1" aria-label="Progress of the shipment">
      {steps.map((step, index) => {
        const done = index <= at;
        return (
          <li key={step} className="min-w-0">
            <span className={cx("block h-1.5 rounded-full", done ? "bg-emerald-600" : "bg-slate-200")} />
            <span
              className={cx(
                "mt-1.5 block truncate text-[11px] sm:text-xs",
                index === at ? "font-semibold text-emerald-800" : done ? "text-slate-700" : "text-slate-400",
              )}
            >
              {step}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

/** The carrier's status for one number: where it is, where it goes, when it arrives, and what happened so far. */
function LiveDetails({
  live,
  carrier,
  mode,
  open,
  onToggle,
}: {
  live: LiveStatus;
  carrier: string | null;
  mode: "sea" | "air" | null;
  open: boolean;
  onToggle: () => void;
}) {
  const waiting = (live.status === "NEW" || live.status === "INPROGRESS") && live.events.length === 0 && !live.error;
  const untracked = live.status === "UNTRACKED";
  const delivered = DONE_STATUSES.includes(live.status);
  const days = live.eta ? daysUntil(live.eta) : null;
  return (
    <div className="mt-3 space-y-4">
      <div
        className={cx(
          "rounded-xl px-4 py-3",
          untracked ? "bg-red-50" : waiting ? "bg-slate-50" : delivered ? "bg-emerald-50" : "bg-sky-50",
        )}
      >
        <p
          className={cx(
            "text-lg font-semibold",
            untracked ? "text-red-800" : waiting ? "text-slate-800" : delivered ? "text-emerald-800" : "text-sky-900",
          )}
        >
          {live.status_label}
        </p>
        <p className="mt-0.5 text-sm text-slate-600">
          {waiting
            ? `${live.provider} is asking ${carrier ?? "the carrier"} for the data. The route, arrival date and events appear here, usually within a few hours: press Refresh to check again.`
            : (STATUS_HELP[live.status] ?? "")}
        </p>
      </div>

      {mode && !waiting && !untracked && <Journey live={live} mode={mode} />}

      {(live.origin || live.destination || live.eta) && (
        <dl className="grid grid-cols-2 gap-3 rounded-xl ring-1 ring-inset ring-slate-200 p-3 text-sm">
          <div className="min-w-0">
            <dt className="text-xs text-slate-500">From</dt>
            <dd className="truncate font-medium text-slate-900">{live.origin ?? "Not known yet"}</dd>
          </div>
          <div className="min-w-0">
            <dt className="text-xs text-slate-500">To</dt>
            <dd className="truncate font-medium text-slate-900">{live.destination ?? "Not known yet"}</dd>
          </div>
          {live.eta && (
            <div className="col-span-2 border-t border-slate-100 pt-3">
              <dt className="text-xs text-slate-500">{delivered ? "Arrived" : "Expected arrival"}</dt>
              <dd className="font-medium text-slate-900">
                {day(live.eta)}
                {!delivered && days !== null && days >= 0 && (
                  <span className="ml-2 font-normal text-slate-500">
                    {days === 0 ? "today" : days === 1 ? "tomorrow" : `in ${days} days`}
                  </span>
                )}
              </dd>
            </div>
          )}
        </dl>
      )}

      {live.error && (
        <p className="flex items-start gap-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
          <Icon.Alert className="mt-0.5 h-4 w-4 shrink-0" />
          {live.error}
        </p>
      )}

      {live.events.length > 0 && (
        <div>
          <button
            type="button"
            onClick={onToggle}
            className="flex w-full items-center justify-between text-sm font-medium text-slate-900"
          >
            What happened so far
            <span className="inline-flex items-center gap-1 text-xs font-normal text-sky-700">
              {open ? "Hide" : `Show ${live.events.length} events`}
              <Icon.Chevron className={cx("h-3 w-3 transition", open && "rotate-180")} />
            </span>
          </button>
          {open && (
            <ol className="mt-3 space-y-3 border-l-2 border-slate-200 pl-4">
              {[...live.events].reverse().map((event, index) => (
                <li key={index} className="relative">
                  <span
                    className={cx(
                      "absolute -left-[23px] top-1 h-3 w-3 rounded-full ring-2 ring-white",
                      event.actual ? "bg-emerald-600" : "bg-slate-300",
                    )}
                  />
                  <p className={cx("text-sm", event.actual ? "font-medium text-slate-900" : "text-slate-500")}>
                    {event.label}
                    {!event.actual && <span className="ml-1.5 text-xs font-normal">(planned)</span>}
                  </p>
                  <p className="text-xs text-slate-500">
                    {[event.place, when(event.at), event.transport].filter(Boolean).join(" · ")}
                  </p>
                </li>
              ))}
            </ol>
          )}
        </div>
      )}

      <p className="text-xs text-slate-400">
        Live data from {live.provider}
        {live.checked_at && `, last checked ${when(live.checked_at)}`}
      </p>
    </div>
  );
}

interface Props {
  tracking: TrackedNumber[];
  /** Null until known (a new tracking list has not asked the API yet). */
  liveTracking: boolean | null;
  /** Changes when the list belongs to another shipment: its live status is brought up to date once. */
  listKey: string;
  /** The shipment's transport mode, to point out a number of another mode. */
  mode?: TransportMode;
  onAdd: (number: string, carrier: string | null) => Promise<void>;
  onRefresh: (force: boolean) => Promise<void>;
  onRemove: (number: string) => Promise<void>;
  onSwitchMode?: (mode: TransportMode) => Promise<void>;
  /** Without the box and heading, when the page already has them. */
  bare?: boolean;
}

export default function TrackingPanel({
  tracking,
  liveTracking,
  listKey,
  mode,
  onAdd,
  onRefresh,
  onRemove,
  onSwitchMode,
  bare = false,
}: Props) {
  const [number, setNumber] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState<string | null>(null);
  const [carriers, setCarriers] = useState<TrackingCarrier[]>([]);
  const [closed, setClosed] = useState<string[]>([]); // numbers whose events are folded away
  const needCarrier = tracking.some((tracked) => !tracked.carrier_id);

  // Once per list: bring the live status up to date (the API reads again only when it is stale).
  const refreshed = useRef<string | null>(null);
  const shouldRefresh = liveTracking === true && tracking.length > 0;
  const refreshOnce = useEffectEvent(() => {
    onRefresh(false).catch(() => undefined);
  });
  useEffect(() => {
    if (!shouldRefresh || refreshed.current === listKey) return;
    refreshed.current = listKey;
    refreshOnce();
  }, [shouldRefresh, listKey]);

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

  async function run(key: string, action: () => Promise<void>): Promise<boolean> {
    setBusy(key);
    setError(null);
    try {
      await action();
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
    if (await run("add", () => onAdd(number, null))) setNumber("");
  }

  const odd = mode
    ? tracking.find((tracked) => {
        const own = modeOf(tracked);
        return own !== null && own !== mode;
      })
    : undefined;
  const mismatch = odd ? modeOf(odd) : null;

  return (
    <div className={bare ? "" : "mb-6 rounded-xl bg-slate-50 p-4 ring-1 ring-inset ring-slate-200"}>
      <div className={cx("flex items-start gap-2", bare ? "justify-end" : "justify-between")}>
        {!bare && <h3 className="text-sm font-medium text-slate-900">Track your shipment</h3>}
        {liveTracking && tracking.some((tracked) => tracked.live) && (
          <Button
            size="sm"
            variant="ghost"
            loading={busy === "refresh"}
            icon={<Icon.Undo className="h-3.5 w-3.5" />}
            onClick={() => run("refresh", () => onRefresh(true))}
          >
            Refresh
          </Button>
        )}
      </div>
      {!bare && (
        <p className="mt-0.5 text-xs text-slate-500">
          Enter the number the carrier or forwarder gave you: air waybill, container or bill of lading number.
        </p>
      )}

      <form
        className={cx("flex flex-wrap gap-2", !bare && "mt-3")}
        onSubmit={(event) => {
          event.preventDefault();
          add();
        }}
      >
        <input
          value={number}
          onChange={(e) => setNumber(e.target.value)}
          placeholder={bare ? "Enter a tracking number" : "e.g. 071-12345675 or MSCU1234566"}
          aria-label="Tracking number"
          maxLength={40}
          className={cx(input, "min-w-0 flex-1 font-mono", bare && "px-3.5 py-3 text-base")}
        />
        <Button
          type="submit"
          size={bare ? "md" : "sm"}
          loading={busy === "add"}
          icon={bare ? <Icon.Search className="h-4 w-4" /> : <Icon.Plus className="h-3.5 w-3.5" />}
        >
          {bare ? "Track" : "Add"}
        </Button>
      </form>
      {error && <p className="mt-2 text-sm text-red-700">{error}</p>}

      {tracking.length > 0 && (
        <ul className="mt-4 space-y-4">
          {tracking.map((tracked) => {
            const own = modeOf(tracked);
            const KindIcon = own === "air" ? Icon.Plane : Icon.Ship;
            return (
            <li key={tracked.number} className="flex flex-wrap items-start gap-x-3 gap-y-2 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-50 text-emerald-700">
                <KindIcon className="h-5 w-5" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-base font-semibold text-slate-900">{tracked.number}</span>
                  <Badge>{tracked.kind_label}</Badge>
                </span>
                {tracked.carrier_name ? (
                  <span className="mt-0.5 block text-sm text-slate-500">{tracked.carrier_name}</span>
                ) : (
                  <select
                    aria-label={`Carrier for ${tracked.number}`}
                    value=""
                    disabled={busy !== null}
                    onChange={(e) =>
                      e.target.value &&
                      run(tracked.number, () => onAdd(tracked.number, e.target.value))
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
              {tracked.carrier_url && !liveTracking && (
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
                onClick={() => run(tracked.number, () => onRemove(tracked.number))}
                disabled={busy !== null}
                className="-mr-1 -mt-1 flex h-8 w-8 items-center justify-center rounded-lg text-slate-400 hover:bg-red-50 hover:text-red-600"
                title="Remove this number"
                aria-label={`Remove ${tracked.number}`}
              >
                <Icon.Close className="h-4 w-4" />
              </button>
              {copied === tracked.number && (
                <span className="basis-full text-xs text-emerald-700">
                  Number copied: paste it into the tracking box on {tracked.carrier_name}&apos;s page.
                </span>
              )}
              {tracked.live ? (
                <div className="basis-full">
                  <LiveDetails
                    live={tracked.live}
                    carrier={tracked.carrier_name}
                    mode={own === "road" ? null : own}
                    open={!closed.includes(tracked.number)}
                    onToggle={() =>
                      setClosed(
                        closed.includes(tracked.number)
                          ? closed.filter((n) => n !== tracked.number)
                          : [...closed, tracked.number],
                      )
                    }
                  />
                </div>
              ) : (
                liveTracking && (
                  <p className="basis-full text-xs text-slate-500">
                    {tracked.kind === "bill_of_lading" && !tracked.carrier_id
                      ? "Pick the carrier to see this bill of lading's status here."
                      : "No live status for this number: a shipment can follow at most 3 numbers live."}
                  </p>
                )
              )}
            </li>
            );
          })}
        </ul>
      )}

      {mismatch && onSwitchMode && (
        <p className="mt-3 flex flex-wrap items-center gap-2 text-sm text-amber-900">
          <Icon.Info className="h-4 w-4 shrink-0" />
          {odd?.number} is {mismatch} cargo, but the process shows {mode}.
          <Button
            size="sm"
            variant="secondary"
            loading={busy === "mode"}
            onClick={() => run("mode", () => onSwitchMode(mismatch))}
          >
            Switch to {mismatch}
          </Button>
        </p>
      )}

      {liveTracking !== null && (
        <p className="mt-3 text-xs text-slate-500">
          {liveTracking
            ? "The status is shown here, from ShipsGo, and checked again every few hours. A bill of lading is followed once its carrier is known."
            : "ClearPath checks the number and opens the carrier's own tracking page; it does not fetch the status itself yet."}
        </p>
      )}
    </div>
  );
}
