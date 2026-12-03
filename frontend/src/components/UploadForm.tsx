"use client";

import { useState } from "react";

import ExtractionView from "@/components/ExtractionView";
import {
  createShipment,
  extractDocument,
  getShipment,
  uploadDocument,
  type DocumentKind,
  type InvoiceData,
  type Shipment,
} from "@/lib/api";

const KINDS: { value: DocumentKind; label: string }[] = [
  { value: "invoice", label: "Commercial invoice" },
  { value: "packing_list", label: "Packing list" },
  { value: "bill_of_lading", label: "Bill of lading / airway bill" },
  { value: "other", label: "Other" },
];

const ACCEPT = "application/pdf,image/jpeg,image/png,image/webp";
const MAX_MB = 15;

function formatSize(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.ceil(bytes / 1024)} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export default function UploadForm() {
  const [shipment, setShipment] = useState<Shipment | null>(null);
  const [reference, setReference] = useState("");
  const [kind, setKind] = useState<DocumentKind>("invoice");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [extractions, setExtractions] = useState<Record<string, InvoiceData>>({});
  const [extracting, setExtracting] = useState<string | null>(null);
  const [extractError, setExtractError] = useState<Record<string, string>>({});

  async function handleExtract(documentId: string) {
    if (!shipment) return;
    setExtracting(documentId);
    setExtractError((current) => ({ ...current, [documentId]: "" }));
    try {
      const result = await extractDocument(shipment.id, documentId);
      setExtractions((current) => ({ ...current, [documentId]: result.data }));
    } catch (err) {
      const message = err instanceof Error ? err.message : "Extraction failed.";
      setExtractError((current) => ({ ...current, [documentId]: message }));
    } finally {
      setExtracting(null);
    }
  }

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!file) return;
    if (file.size > MAX_MB * 1024 * 1024) {
      setError(`The file is larger than ${MAX_MB} MB.`);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const current = shipment ?? (await createShipment(reference));
      await uploadDocument(current.id, file, kind);
      setShipment(await getShipment(current.id));
      setFile(null);
      (event.target as HTMLFormElement).reset();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
      <h2 className="text-lg font-semibold text-slate-900">1. Upload your shipment documents</h2>
      <p className="mt-1 text-sm text-slate-600">PDF or photo, up to {MAX_MB} MB each.</p>

      <form onSubmit={handleSubmit} className="mt-5 grid gap-4">
        {!shipment && (
          <label className="grid gap-1 text-sm">
            <span className="font-medium text-slate-700">Shipment reference (optional)</span>
            <input
              value={reference}
              onChange={(e) => setReference(e.target.value)}
              placeholder="e.g. PO-2026-114"
              className="rounded-lg border border-slate-300 px-3 py-2 focus:border-emerald-600 focus:outline-none"
            />
          </label>
        )}

        <label className="grid gap-1 text-sm">
          <span className="font-medium text-slate-700">Document type</span>
          <select
            value={kind}
            onChange={(e) => setKind(e.target.value as DocumentKind)}
            className="rounded-lg border border-slate-300 px-3 py-2 focus:border-emerald-600 focus:outline-none"
          >
            {KINDS.map((k) => (
              <option key={k.value} value={k.value}>
                {k.label}
              </option>
            ))}
          </select>
        </label>

        <label className="grid gap-1 text-sm">
          <span className="font-medium text-slate-700">File</span>
          <input
            type="file"
            accept={ACCEPT}
            required
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            className="rounded-lg border border-dashed border-slate-300 px-3 py-6 text-slate-600 file:mr-3 file:rounded-md file:border-0 file:bg-emerald-50 file:px-3 file:py-1.5 file:text-emerald-700"
          />
        </label>

        {error && <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

        <button
          type="submit"
          disabled={!file || busy}
          className="rounded-lg bg-emerald-700 px-4 py-2.5 font-medium text-white hover:bg-emerald-800 disabled:cursor-not-allowed disabled:bg-slate-300"
        >
          {busy ? "Uploading…" : "Upload"}
        </button>
      </form>

      {shipment && (
        <div className="mt-6 border-t border-slate-100 pt-4">
          <p className="text-sm text-slate-600">
            Shipment <span className="font-mono text-slate-900">{shipment.reference ?? shipment.id.slice(0, 8)}</span>
          </p>
          <ul className="mt-2 divide-y divide-slate-100">
            {shipment.documents.map((doc) => (
              <li key={doc.id} className="py-3 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-slate-900">{doc.filename}</span>
                  <span className="flex items-center gap-3 text-slate-500">
                    {KINDS.find((k) => k.value === doc.kind)?.label} · {formatSize(doc.size_bytes)}
                    <button
                      type="button"
                      onClick={() => handleExtract(doc.id)}
                      disabled={extracting !== null}
                      className="rounded-md border border-emerald-700 px-3 py-1 text-xs font-medium text-emerald-800 hover:bg-emerald-50 disabled:cursor-not-allowed disabled:border-slate-300 disabled:text-slate-400"
                    >
                      {extracting === doc.id ? "Reading…" : extractions[doc.id] ? "Extract again" : "Extract line items"}
                    </button>
                  </span>
                </div>
                {extractError[doc.id] && (
                  <p className="mt-2 rounded-lg bg-red-50 px-3 py-2 text-red-700">{extractError[doc.id]}</p>
                )}
                {extractions[doc.id] && (
                  <ExtractionView data={extractions[doc.id]} shipmentId={shipment.id} documentId={doc.id} />
                )}
              </li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-slate-500">Next phases: HS code suggestions and duty estimates.</p>
        </div>
      )}
    </section>
  );
}
