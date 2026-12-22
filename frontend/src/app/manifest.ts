import type { MetadataRoute } from "next";

/** Makes ClearPath installable as an app (Add to Home Screen / Install app). */
export const dynamic = "force-static";

export default function manifest(): MetadataRoute.Manifest {
  return {
    id: "/",
    name: "ClearPath: customs and import assistant",
    short_name: "ClearPath",
    description: "Read invoices, find HS codes, estimate duties and taxes, and follow the shipment through customs.",
    start_url: "/shipment/",
    scope: "/",
    display: "standalone",
    orientation: "any",
    background_color: "#f8fafc",
    theme_color: "#047857",
    categories: ["business", "finance", "productivity"],
    icons: [
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/icons/icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
    shortcuts: [
      { name: "New shipment", url: "/shipment/", icons: [{ src: "/icons/icon-192.png", sizes: "192x192" }] },
      { name: "Track shipment", url: "/track/", icons: [{ src: "/icons/icon-192.png", sizes: "192x192" }] },
      { name: "Tariff lookup", url: "/tariff/", icons: [{ src: "/icons/icon-192.png", sizes: "192x192" }] },
    ],
  };
}
