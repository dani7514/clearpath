import type { Metadata } from "next";

import AccessGate from "@/components/AccessGate";
import TrackShipment from "@/components/TrackShipment";

export const metadata: Metadata = {
  title: "Track shipment · ClearPath",
};

export default function TrackPage() {
  return (
    <AccessGate next="/track" what="track your shipments">
    <div className="mx-auto w-full max-w-3xl px-4 py-8 sm:px-6 sm:py-10">
      <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Track shipment</h1>
      <p className="mt-1 text-sm text-slate-600">
        Enter the number the carrier or forwarder gave you: an air waybill, container or bill of lading number. No
        invoice needed.
      </p>
      <div className="mt-6">
        <TrackShipment />
      </div>
    </div>
    </AccessGate>
  );
}
