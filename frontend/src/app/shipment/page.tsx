import type { Metadata } from "next";

import AccessGate from "@/components/AccessGate";
import Workspace from "@/components/Workspace";

export const metadata: Metadata = {
  title: "New shipment · ClearPath",
};

export default function ShipmentPage() {
  return (
    <AccessGate next="/shipment" what="start a shipment">
      <Workspace />
    </AccessGate>
  );
}
