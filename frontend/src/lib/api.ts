export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type DocumentKind = "invoice" | "packing_list" | "bill_of_lading" | "other";

export interface TariffLine {
  hs_code: string;
  description: string;
  unit: string | null;
  duty_rate: number;
  excise_rate: number;
  vat_rate: number;
  surtax_rate: number;
  withholding_rate: number;
}

export interface UploadedDocument {
  id: string;
  kind: DocumentKind;
  filename: string;
  content_type: string;
  size_bytes: number;
  uploaded_at: string;
}

export interface Shipment {
  id: string;
  reference: string | null;
  status: string;
  created_at: string;
  documents: UploadedDocument[];
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, init);
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") message = body.detail;
    } catch {
      // keep the generic message
    }
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}

export function createShipment(reference?: string): Promise<Shipment> {
  return request("/shipments", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ reference: reference || null }),
  });
}

export function uploadDocument(shipmentId: string, file: File, kind: DocumentKind): Promise<UploadedDocument> {
  const form = new FormData();
  form.append("file", file);
  form.append("kind", kind);
  return request(`/shipments/${shipmentId}/documents`, { method: "POST", body: form });
}

export function getShipment(shipmentId: string): Promise<Shipment> {
  return request(`/shipments/${shipmentId}`);
}

export function searchTariff(query: string): Promise<TariffLine[]> {
  return request(`/tariff/search?q=${encodeURIComponent(query)}&limit=20`);
}
