"use client";

import { useRef, useState } from "react";

import CountrySelect from "@/components/CountrySelect";
import ManualEntry from "@/components/ManualEntry";
import { cx, ErrorNote, Icon, Spinner } from "@/components/ui";
import { ETHIOPIA, type Country, type ManualInvoice } from "@/lib/api";

const ACCEPT = "application/pdf,image/jpeg,image/png,image/webp";
export const MAX_MB = 15;

const SAMPLES = [
  { file: "sample-invoice-electronics.pdf", label: "Electronics", detail: "Phones, power banks, solar panels · USD, FOB" },
  { file: "sample-invoice-cosmetics.pdf", label: "Cosmetics", detail: "Lipstick, perfume, face cream · USD, CIF" },
  { file: "sample-invoice-with-errors.pdf", label: "Clothing & machinery", detail: "Has a totals mismatch · EUR, EXW" },
  {
    file: "sample-proforma-security-cameras.pdf",
    label: "Security cameras",
    detail: "Proforma with HS codes printed · USD, FCA, by air",
  },
];

interface Props {
  busy: string | null; // what is happening, e.g. "Uploading…", or null
  error: string | null;
  demo: boolean;
  onFile: (file: File, reference: string, destination: Country) => void;
  onManual: (invoice: ManualInvoice, insuranceEtb: string, destination: Country) => void;
}

const ETHIOPIA_COUNTRY: Country = { code: ETHIOPIA, name: "Ethiopia", full: true, duty_data: true };

export default function UploadStep({ busy, error, demo, onFile, onManual }: Props) {
  const [mode, setMode] = useState<"upload" | "manual">("upload");
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [reference, setReference] = useState("");
  const [destination, setDestination] = useState<Country>(ETHIOPIA_COUNTRY);
  const ethiopia = destination.code === ETHIOPIA;
  const [localError, setLocalError] = useState<string | null>(null);

  function accept(file: File | undefined) {
    if (!file) return;
    if (!ACCEPT.split(",").includes(file.type)) {
      setLocalError("Use a PDF or a photo (JPEG, PNG or WebP).");
      return;
    }
    if (file.size > MAX_MB * 1024 * 1024) {
      setLocalError(`The file is larger than ${MAX_MB} MB.`);
      return;
    }
    setLocalError(null);
    onFile(file, reference, destination);
  }

  async function loadSample(name: string) {
    const response = await fetch(`/samples/${name}`);
    const blob = await response.blob();
    accept(new File([blob], name, { type: "application/pdf" }));
  }

  return (
    <div className="mx-auto max-w-3xl">
      <div className="text-center">
        <h1 className="text-3xl font-semibold tracking-tight text-slate-900 sm:text-4xl">
          From invoice to customs estimate in minutes
        </h1>
        <p className="mx-auto mt-3 max-w-2xl text-base text-slate-600">
          {ethiopia
            ? "Upload a commercial invoice. ClearPath reads the line items, suggests HS codes from the official Ethiopian tariff, estimates every tax in birr and lists the documents and permits you need."
            : `Upload a commercial invoice. ClearPath reads the line items, suggests HS codes and estimates the customs duty in ${destination.name}.`}
        </p>
        <div className="mt-5 flex flex-wrap items-center justify-center gap-2 text-sm">
          <label htmlFor="destination" className="text-slate-600">
            Importing into
          </label>
          <CountrySelect
            id="destination"
            value={destination.code}
            onChange={setDestination}
            disabled={busy !== null}
            className="w-full max-w-xs rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-emerald-600 focus:outline-none sm:w-auto sm:py-1.5"
          />
        </div>
        {!ethiopia && (
          <p className="mx-auto mt-2 max-w-xl text-xs text-slate-500">
            {destination.duty_data
              ? `For ${destination.name}: invoice reading, HS codes (the 6 digits every country shares), customs duty from the World Bank's tariff data, VAT at the standard rate, and the general steps. Excise, other taxes and local permits are covered for Ethiopia only.`
              : `No duty data for ${destination.name}: invoice reading, HS codes (the 6 digits every country shares) and the general steps only.`}
          </p>
        )}
      </div>

      {!demo && (
        <p className="mx-auto mt-6 flex max-w-2xl items-start gap-2 rounded-xl bg-sky-50 px-4 py-3 text-left text-sm text-sky-900 ring-1 ring-inset ring-sky-200">
          <Icon.Info className="mt-0.5 h-4 w-4 shrink-0" />
          <span>
            <span className="font-medium">Beta.</span> Invoices are read by Google Gemini&apos;s free tier, and
            Google may use what is sent to improve its products. Don&apos;t upload documents you must keep
            confidential: for those, choose <span className="font-medium">Type in goods</span>.
          </span>
        </p>
      )}

      {demo && (
        <p className="mx-auto mt-6 flex max-w-2xl items-start gap-2 rounded-xl bg-amber-50 px-4 py-3 text-left text-sm text-amber-900 ring-1 ring-inset ring-amber-200">
          <Icon.Info className="mt-0.5 h-4 w-4 shrink-0" />
          <span>
            <span className="font-medium">Public demo.</span> Invoice reading works with the fictional sample
            invoices only, so no business data is sent to the AI; their AI results were computed once and are
            replayed. For your own goods, choose <span className="font-medium">Type in goods</span>: no AI, free to
            use.
          </span>
        </p>
      )}

      <div className="mt-8 flex justify-center">
        <div className="inline-flex rounded-xl bg-slate-200/70 p-1" role="tablist" aria-label="How to add the goods">
          {([
            ["upload", "Upload an invoice", Icon.Upload],
            ["manual", "Type in goods", Icon.Pencil],
          ] as const).map(([value, label, TabIcon]) => (
            <button
              key={value}
              type="button"
              role="tab"
              aria-selected={mode === value}
              onClick={() => setMode(value)}
              className={cx(
                "inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm transition",
                mode === value ? "bg-white font-medium text-slate-900 shadow-sm" : "text-slate-600 hover:text-slate-900",
              )}
            >
              <TabIcon className="h-4 w-4" />
              {label}
            </button>
          ))}
        </div>
      </div>

      {mode === "manual" ? (
        <ManualEntry
          busy={busy !== null}
          error={error}
          country={destination.name}
          onSubmit={(invoice, insuranceEtb) => onManual(invoice, insuranceEtb, destination)}
        />
      ) : (
      <>
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          if (!busy) accept(e.dataTransfer.files?.[0]);
        }}
        className={cx(
          "mt-6 rounded-2xl border-2 border-dashed bg-white px-6 py-12 text-center transition-colors",
          dragging ? "border-emerald-500 bg-emerald-50/50" : "border-slate-300",
        )}
      >
        {busy ? (
          <div className="flex flex-col items-center gap-3 text-slate-700">
            <Spinner className="h-8 w-8 text-emerald-700" />
            <p className="font-medium">{busy}</p>
            <p className="text-sm text-slate-500">This usually takes 5 to 20 seconds.</p>
          </div>
        ) : (
          <>
            <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-emerald-50 text-emerald-700">
              <Icon.Upload className="h-6 w-6" />
            </span>
            <p className="mt-4 font-medium text-slate-900">Drop your invoice here</p>
            <p className="mt-1 text-sm text-slate-500">PDF or photo, up to {MAX_MB} MB</p>
            <button
              type="button"
              onClick={() => input.current?.click()}
              className="mt-5 rounded-lg bg-emerald-700 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-emerald-800"
            >
              Choose file
            </button>
            <input
              ref={input}
              type="file"
              accept={ACCEPT}
              className="sr-only"
              onChange={(e) => accept(e.target.files?.[0] ?? undefined)}
            />
            <div className="mx-auto mt-6 flex max-w-xs items-center gap-2 text-left">
              <label htmlFor="reference" className="shrink-0 text-xs text-slate-500">
                Reference
              </label>
              <input
                id="reference"
                value={reference}
                onChange={(e) => setReference(e.target.value)}
                placeholder="optional, e.g. PO-2026-114"
                className="w-full rounded-md border border-slate-200 px-2 py-1 text-sm placeholder:text-slate-400 focus:border-emerald-600 focus:outline-none"
              />
            </div>
          </>
        )}
      </div>

      {(localError || error) && (
        <div className="mt-4">
          <ErrorNote>{localError || error}</ErrorNote>
        </div>
      )}

      <div className="mt-10">
        <p className="text-center text-sm font-medium text-slate-700">No invoice at hand? Try a sample</p>
        <p className="text-center text-xs text-slate-500">Fictional companies and values, made for testing</p>
        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {SAMPLES.map((sample) => (
            <button
              key={sample.file}
              type="button"
              disabled={busy !== null}
              onClick={() => loadSample(sample.file)}
              className="group flex items-start gap-3 rounded-xl border border-slate-200 bg-white p-4 text-left shadow-sm transition hover:border-emerald-300 hover:shadow disabled:opacity-50"
            >
              <Icon.File className="mt-0.5 h-5 w-5 shrink-0 text-slate-400 group-hover:text-emerald-700" />
              <span>
                <span className="block text-sm font-medium text-slate-900">{sample.label}</span>
                <span className="mt-0.5 block text-xs text-slate-500">{sample.detail}</span>
              </span>
            </button>
          ))}
        </div>
      </div>
      </>
      )}

      <ol className="mt-12 grid gap-4 text-sm sm:grid-cols-4">
        {[
          ["Read", "Line items, values and Incoterm are read from the invoice."],
          ["Classify", "An agent picks 8-digit HS codes using the tariff's legal notes."],
          ethiopia
            ? ["Estimate", "Duty, excise, VAT, surtax and levies in birr, computed exactly."]
            : ["Estimate", "Duty from the country's tariff and VAT at its standard rate, computed exactly."],
          ethiopia
            ? ["Prepare", "Permits and documents per agency, plus a PDF report."]
            : ["Prepare", "Documents and the clearance steps, plus a PDF report."],
        ].map(([title, text], index) => (
          <li key={title} className="rounded-xl bg-white/60 p-4 ring-1 ring-slate-200">
            <span className="text-xs font-semibold text-emerald-700">0{index + 1}</span>
            <p className="mt-1 font-medium text-slate-900">{title}</p>
            <p className="mt-1 text-slate-500">{text}</p>
          </li>
        ))}
      </ol>
    </div>
  );
}
