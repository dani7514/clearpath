import type { Metadata } from "next";

import MyShipments from "@/components/MyShipments";

export const metadata: Metadata = { title: "My shipments · ClearPath" };

export default function ShipmentsPage() {
  return <MyShipments />;
}
