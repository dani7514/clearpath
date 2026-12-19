"use client";

import { useEffect, useState } from "react";

import TrackingPanel from "@/components/TrackingPanel";
import { Card, ErrorNote } from "@/components/ui";
import {
  addToTrackingList,
  createShipment,
  getTrackingList,
  refreshTrackingList,
  removeFromTrackingList,
  type TrackingList,
} from "@/lib/api";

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
  const [list, setList] = useState<TrackingList>({ tracking: [], live_tracking: false });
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
        tracking={list.tracking}
        liveTracking={list.live_tracking}
        listKey={listId ?? "new"}
        onAdd={async (number, carrier) => setList(await addToTrackingList(await ensureList(), number, carrier))}
        onRefresh={async (force) => {
          if (listId) setList(await refreshTrackingList(listId, force));
        }}
        onRemove={async (number) => {
          if (listId) setList(await removeFromTrackingList(listId, number));
        }}
      />
      {list.tracking.length > 0 && (
        <p className="mt-3 text-xs text-slate-500">
          Your numbers are saved for this browser: come back to this page to see the latest status.
        </p>
      )}
    </Card>
  );
}
