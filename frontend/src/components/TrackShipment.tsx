"use client";

import { useEffect, useState } from "react";

import TrackingPanel from "@/components/TrackingPanel";
import { Card, ErrorNote, Icon } from "@/components/ui";
import {
  addToTrackingList,
  createShipment,
  getTrackingList,
  refreshTrackingList,
  removeFromTrackingList,
  type TrackingList,
} from "@/lib/api";

const EXAMPLES = [
  {
    icon: Icon.Plane,
    title: "Air waybill",
    example: "071-12345675",
    help: "11 digits from the airline. The first 3 name the airline: 071 is Ethiopian Airlines.",
  },
  {
    icon: Icon.Ship,
    title: "Container",
    example: "MSCU1234566",
    help: "4 letters and 7 digits, painted on the container and printed on the bill of lading.",
  },
  {
    icon: Icon.Doc,
    title: "Bill of lading",
    example: "ESLADD20260042",
    help: "From the shipping line's bill of lading. You may be asked which line issued it.",
  },
];

/** This browser's tracking list is kept on the server; the browser only remembers which one it is. */
const STORAGE_KEY = "clearpath.tracking-list";

function storedId(): string | null {
  try {
    return localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

export default function TrackShipment() {
  const [listId, setListId] = useState<string | null>(null);
  const [list, setList] = useState<TrackingList | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const id = storedId();
    let cancelled = false;
    (id ? getTrackingList(id) : Promise.resolve(null))
      .then((found) => {
        if (cancelled) return;
        if (found && id) {
          setListId(id);
          setList(found);
        }
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        if (err instanceof Error && /not found/i.test(err.message)) {
          localStorage.removeItem(STORAGE_KEY); // the list is gone: start a new one on the next number
        } else {
          setError(err instanceof Error ? err.message : "Could not load your tracking numbers.");
        }
      })
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, []);

  /** The list's id, made on the first number added. */
  async function ensureList(): Promise<string> {
    if (listId) return listId;
    const shipment = await createShipment("Tracking");
    try {
      localStorage.setItem(STORAGE_KEY, shipment.id);
    } catch {
      // private mode: the list lasts until the page is closed
    }
    setListId(shipment.id);
    return shipment.id;
  }

  if (loading) {
    return (
      <Card className="p-5 sm:p-6">
        <div className="h-24 animate-pulse rounded-lg bg-slate-100" />
      </Card>
    );
  }

  return (
    <Card className="p-5 sm:p-6">
      {error && (
        <div className="mb-4">
          <ErrorNote>{error}</ErrorNote>
        </div>
      )}
      <TrackingPanel
        bare
        tracking={list?.tracking ?? []}
        liveTracking={list?.live_tracking ?? null}
        listKey={listId ?? "new"}
        onAdd={async (number, carrier) => setList(await addToTrackingList(await ensureList(), number, carrier))}
        onRefresh={async (force) => {
          if (listId) setList(await refreshTrackingList(listId, force));
        }}
        onRemove={async (number) => {
          if (listId) setList(await removeFromTrackingList(listId, number));
        }}
      />
      {list && list.tracking.length > 0 ? (
        <p className="mt-4 text-xs text-slate-500">
          Your numbers are saved on this phone or browser: come back to this page to see the latest status.
        </p>
      ) : (
        <div className="mt-6">
          <p className="text-sm font-medium text-slate-900">Which number do I enter?</p>
          <ul className="mt-3 grid gap-3 sm:grid-cols-3">
            {EXAMPLES.map(({ icon: KindIcon, title, example, help }) => (
              <li key={title} className="rounded-xl bg-slate-50 p-3.5 ring-1 ring-inset ring-slate-200">
                <span className="flex items-center gap-2 text-sm font-medium text-slate-900">
                  <KindIcon className="h-4 w-4 text-emerald-700" />
                  {title}
                </span>
                <span className="mt-1.5 block font-mono text-sm text-slate-700">{example}</span>
                <span className="mt-1 block text-xs text-slate-500">{help}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}
