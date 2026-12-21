import type { Metadata } from "next";

import Workspace from "@/components/Workspace";

export const metadata: Metadata = {
  title: "New shipment · ClearPath",
};

export default function ShipmentPage() {
  return <Workspace />;
}
