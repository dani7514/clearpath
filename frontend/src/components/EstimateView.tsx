"use client";

import { Fragment, useState } from "react";

import { downloadReport, estimateDocument, type Estimate, type InvoiceData } from "@/lib/api";

function birr(value: string): string {
  return Number(value).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function foreign(value: string): string {
  return Number(value).toLocaleString("en-US", { maximumFractionDigits: 2 });
}

interface Props {
  data: InvoiceData;
  shipmentId: string;
  documentId: string;
}

export default function EstimateView({ data, shipmentId, documentId }: Props) {
  const [freight, setFreight] = useState(data.freight_cost?.toString() ?? "");
  const [insurance, setInsurance] = useState(data.insurance_cost?.toString() ?? "");
  const [incoterm, setIncoterm] = useState(data.incoterm ?? "");
  const [result, setResult] = useState<Estimate | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState<number | null>(null);

  const options = () => ({
    freight: freight.trim() || "0",
    insurance: insurance.trim() || "0",
    incoterm: incoterm.trim() || undefined,
  });

  async function report() {
    setError(null);
    try {
      await downloadReport(shipmentId, documentId, options());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Report failed.");
    }
  }

  async function run() {
    setBusy(true);
    setError(null);
    try {
      setResult(await estimateDocument(shipmentId, documentId, options()));
    } catch (err) {
      setResult(null);
      setError(err instanceof Error ? err.message : "Estimate failed.");
    } finally {
      setBusy(false);
    }
  }

  const currency = data.currency ?? "";
  const input = "w-28 rounded-md border border-slate-300 px-2 py-1 text-sm";

  return (
    <div className="mt-6 border-t border-slate-200 pt-4">
      <h3 className="text-sm font-semibold text-slate-900">Duties and taxes</h3>
      <div className="mt-2 flex flex-wrap items-end gap-3 text-sm">
        <label className="flex flex-col gap-1">
          <span className="text-xs text-slate-500">Freight ({currency})</span>
          <input className={input} inputMode="decimal" value={freight} onChange={(e) => setFreight(e.target.value)} />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-xs text-slate-500">Insurance ({currency})</span>
          <input
            className={input}
            inputMode="decimal"
            value={insurance}
            onChange={(e) => setInsurance(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-xs text-slate-500">Incoterm</span>
          <input className={`${input} w-20 uppercase`} value={incoterm} onChange={(e) => setIncoterm(e.target.value)} />
        </label>
        <button
          type="button"
          onClick={run}
          disabled={busy}
          className="rounded-lg bg-emerald-700 px-3 py-1.5 font-medium text-white hover:bg-emerald-600 disabled:opacity-50"
        >
          {busy ? "Calculating…" : result ? "Recalculate" : "Estimate duties & taxes"}
        </button>
        <button
          type="button"
          onClick={report}
          className="rounded-lg border border-slate-300 px-3 py-1.5 font-medium text-slate-700 hover:bg-white"
          title="Invoice, HS codes, taxes, documents and permits in one PDF"
        >
          Download PDF report
        </button>
      </div>
      {error && <p className="mt-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

      {result && (
        <div className="mt-4 space-y-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="rounded-lg bg-white p-3 ring-1 ring-slate-200">
              <p className="text-xs uppercase tracking-wide text-slate-500">Customs value (CIF)</p>
              <p className="text-lg font-semibold tabular-nums">{birr(result.cif_etb)} ETB</p>
              <p className="text-xs text-slate-500">
                {foreign(result.cif_foreign)} {result.currency} × {Number(result.exchange_rate).toFixed(4)}
                {result.rate_date ? ` (rate of ${result.rate_date})` : ""}
              </p>
            </div>
            <div className="rounded-lg bg-white p-3 ring-1 ring-slate-200">
              <p className="text-xs uppercase tracking-wide text-slate-500">Taxes</p>
              <p className="text-lg font-semibold tabular-nums">{birr(result.final_taxes)} ETB</p>
              <p className="text-xs text-slate-500">+ {birr(result.withholding)} withholding (creditable)</p>
            </div>
            <div className="rounded-lg bg-emerald-50 p-3 ring-1 ring-emerald-200">
              <p className="text-xs uppercase tracking-wide text-emerald-800">Total to pay at customs</p>
              <p className="text-lg font-semibold tabular-nums text-emerald-900">{birr(result.total_payable)} ETB</p>
            </div>
          </div>

          <table className="w-full text-sm">
            <tbody className="divide-y divide-slate-200">
              {result.totals.map((total) => (
                <tr key={total.code}>
                  <td className="px-2 py-1">{total.name}</td>
                  <td className="px-2 py-1 text-right tabular-nums">{birr(total.amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-2 py-1.5">#</th>
                  <th className="px-2 py-1.5">Item</th>
                  <th className="px-2 py-1.5">HS code</th>
                  <th className="px-2 py-1.5 text-right">CIF (ETB)</th>
                  <th className="px-2 py-1.5 text-right">Taxes</th>
                  <th className="px-2 py-1.5 text-right">Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {result.lines.map((line) => (
                  <Fragment key={line.index}>
                    <tr
                      className="cursor-pointer hover:bg-white"
                      onClick={() => setOpen(open === line.index ? null : line.index)}
                      title="Show the calculation"
                    >
                      <td className="px-2 py-1.5 text-slate-500">{line.index + 1}</td>
                      <td className="px-2 py-1.5">{line.description}</td>
                      <td className="px-2 py-1.5 font-mono">{line.hs_code}</td>
                      <td className="px-2 py-1.5 text-right tabular-nums">{birr(line.cif_etb)}</td>
                      <td className="px-2 py-1.5 text-right tabular-nums">{birr(line.final_taxes)}</td>
                      <td className="px-2 py-1.5 text-right tabular-nums">{birr(line.total_payable)}</td>
                    </tr>
                    {open === line.index && (
                      <tr>
                        <td />
                        <td colSpan={5} className="px-2 pb-3">
                          <div className="rounded-lg bg-white p-3 text-xs ring-1 ring-slate-200">
                            <p className="mb-2 text-slate-600">
                              CIF = {foreign(line.value)} + freight {foreign(line.freight_share)} + insurance{" "}
                              {foreign(line.insurance_share)} = {foreign(line.cif_foreign)} {result.currency} ={" "}
                              {birr(line.cif_etb)} ETB
                            </p>
                            <table className="w-full">
                              <tbody>
                                {line.taxes.map((tax) => (
                                  <tr key={tax.code}>
                                    <td className="py-0.5 pr-2">{tax.name}</td>
                                    <td className="py-0.5 pr-2 text-slate-500">
                                      ({tax.formula}) {birr(tax.base)} × {Number(tax.rate)}%
                                    </td>
                                    <td className="py-0.5 text-right tabular-nums">{birr(tax.amount)}</td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>

          {result.warnings.length > 0 && (
            <ul className="space-y-1 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
              {result.warnings.map((warning, index) => (
                <li key={index}>⚠ {warning}</li>
              ))}
            </ul>
          )}
          <details className="text-xs text-slate-500">
            <summary className="cursor-pointer">How this is calculated</summary>
            <ul className="mt-1 list-disc pl-5">
              {result.assumptions.map((assumption, index) => (
                <li key={index}>{assumption}</li>
              ))}
            </ul>
          </details>
        </div>
      )}
    </div>
  );
}
