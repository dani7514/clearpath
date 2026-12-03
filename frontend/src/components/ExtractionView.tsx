"use client";

import { Fragment, useCallback, useEffect, useState } from "react";

import ChecklistView from "@/components/ChecklistView";
import EstimateView from "@/components/EstimateView";
import HsCodeCell from "@/components/HsCodeCell";

import {
  classifyDocument,
  getClassifications,
  type Classification,
  type InvoiceData,
  type LineClassification,
} from "@/lib/api";

function num(value: number | null, digits = 2): string {
  return value === null
    ? "—"
    : value.toLocaleString("en-US", {
        minimumFractionDigits: 0,
        maximumFractionDigits: digits,
      });
}

function Field({ label, value }: { label: string; value: string | null }) {
  return (
    <div>
      <dt className="text-xs uppercase tracking-wide text-slate-500">
        {label}
      </dt>
      <dd className="text-sm text-slate-900">{value || "—"}</dd>
    </div>
  );
}

function formatCode(code: string): string {
  return `${code.slice(0, 4)}.${code.slice(4, 6)}.${code.slice(6)}`;
}

function ClassificationDetails({ result }: { result: Classification }) {
  return (
    <div className="space-y-2 rounded-lg bg-white p-3 text-sm ring-1 ring-slate-200">
      <p>
        <span className="font-mono font-medium">
          {formatCode(result.hs_code)}
        </span>{" "}
        <span className="text-slate-600">{result.tariff_description}</span>
      </p>
      <p className="text-slate-700">{result.reasoning}</p>
      <p className="text-xs text-slate-500">
        Duty {result.duty_rate}% · Excise {result.excise_rate}% · VAT{" "}
        {result.vat_rate}% · Surtax {result.surtax_rate}% · Withholding{" "}
        {result.withholding_rate}%
      </p>
      {result.alternatives.length > 0 && (
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
            Also considered
          </p>
          <ul className="list-disc pl-5 text-slate-700">
            {result.alternatives.map((alternative) => (
              <li key={alternative.hs_code}>
                <span className="font-mono">
                  {formatCode(alternative.hs_code)}
                </span>
                : {alternative.reason_rejected}
              </li>
            ))}
          </ul>
        </div>
      )}
      {result.questions.length > 0 && (
        <div className="rounded-md bg-amber-50 p-2 text-amber-900">
          <p className="text-xs font-medium uppercase tracking-wide">
            To confirm the code
          </p>
          <ul className="list-disc pl-5">
            {result.questions.map((question, index) => (
              <li key={index}>{question}</li>
            ))}
          </ul>
        </div>
      )}
      <p className="text-xs text-slate-400">
        {result.steps.length} steps by {result.model}:{" "}
        {result.steps.map((step) => step.tool).join(" → ")}
      </p>
    </div>
  );
}

interface Props {
  data: InvoiceData;
  shipmentId: string;
  documentId: string;
}

export default function ExtractionView({
  data,
  shipmentId,
  documentId,
}: Props) {
  const [classifications, setClassifications] = useState<
    Record<number, LineClassification>
  >({});
  const [classifying, setClassifying] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  // Bumped whenever codes change, so the estimate and checklist are recalculated from scratch.
  const [codesVersion, setCodesVersion] = useState(0);

  const reload = useCallback(async () => {
    const results = await getClassifications(shipmentId, documentId);
    setClassifications(Object.fromEntries(results.map((r) => [r.item_index, r])));
    setCodesVersion((version) => version + 1);
  }, [shipmentId, documentId]);

  useEffect(() => {
    // Show earlier classifications and reviews of this document, if any.
    let cancelled = false;
    getClassifications(shipmentId, documentId)
      .then((results) => {
        if (!cancelled) setClassifications(Object.fromEntries(results.map((r) => [r.item_index, r])));
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [shipmentId, documentId]);

  async function classify() {
    setClassifying(true);
    setError(null);
    try {
      const results = await classifyDocument(shipmentId, documentId);
      const failed = Object.fromEntries(results.filter((r) => r.error).map((r) => [r.item_index, r]));
      await reload();
      // keep the per-line errors from this run (the stored list only has successes and reviews)
      setClassifications((current) => {
        const merged = { ...current };
        for (const [index, line] of Object.entries(failed)) {
          merged[Number(index)] = { ...line, review: current[Number(index)]?.review ?? null };
        }
        return merged;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Classification failed.");
    } finally {
      setClassifying(false);
    }
  }

  const hasClassifications = Object.keys(classifications).length > 0;

  return (
    <div className="mt-3 rounded-xl bg-slate-50 p-4">
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Field label="Invoice no." value={data.invoice_number} />
        <Field label="Date" value={data.invoice_date} />
        <Field
          label="Seller"
          value={[data.seller.name, data.seller.country]
            .filter(Boolean)
            .join(", ")}
        />
        <Field label="Origin" value={data.country_of_origin} />
        <Field label="Currency" value={data.currency} />
        <Field label="Incoterm" value={data.incoterm} />
        <Field
          label="Freight"
          value={data.freight_cost === null ? null : num(data.freight_cost)}
        />
        <Field
          label="Invoice total"
          value={data.invoice_total === null ? null : num(data.invoice_total)}
        />
      </dl>

      <div className="mt-4 overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-2 py-1.5">#</th>
              <th className="px-2 py-1.5">Description</th>
              <th className="px-2 py-1.5 text-right">Qty</th>
              <th className="px-2 py-1.5">Unit</th>
              <th className="px-2 py-1.5 text-right">Unit price</th>
              <th className="px-2 py-1.5 text-right">Total</th>
              <th className="px-2 py-1.5">HS code</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {data.line_items.map((item, index) => {
              const classification = classifications[index];
              const result = classification?.result;
              return (
                <Fragment key={index}>
                  <tr>
                    <td className="px-2 py-1.5 text-slate-500">{index + 1}</td>
                    <td className="px-2 py-1.5">{item.description}</td>
                    <td className="px-2 py-1.5 text-right tabular-nums">
                      {num(item.quantity, 3)}
                    </td>
                    <td className="px-2 py-1.5">{item.unit ?? "—"}</td>
                    <td className="px-2 py-1.5 text-right tabular-nums">
                      {num(item.unit_price)}
                    </td>
                    <td className="px-2 py-1.5 text-right tabular-nums">
                      {num(item.total_price)}
                    </td>
                    <td className="px-2 py-1.5 whitespace-nowrap">
                      <HsCodeCell
                        shipmentId={shipmentId}
                        documentId={documentId}
                        index={index}
                        line={classification}
                        printedCode={item.hs_code_on_document}
                        onToggleDetails={() => setOpen(open === index ? null : index)}
                        onChanged={reload}
                      />
                    </td>
                  </tr>
                  {result && open === index && (
                    <tr>
                      <td />
                      <td colSpan={6} className="px-2 pb-3">
                        <ClassificationDetails result={result} />
                      </td>
                    </tr>
                  )}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={classify}
          disabled={classifying || data.line_items.length === 0}
          className="rounded-lg bg-slate-900 px-3 py-1.5 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
        >
          {classifying
            ? `Classifying ${data.line_items.length} items…`
            : hasClassifications
              ? "Classify again"
              : "Suggest HS codes"}
        </button>
        {hasClassifications && !classifying && (
          <span className="text-xs text-slate-500">
            Click a code to see the reasoning; ✓ confirms it, edit corrects
            it. A licensed agent must confirm the final codes.
          </span>
        )}
      </div>
      {error && (
        <p className="mt-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </p>
      )}

      {data.warnings.length > 0 && (
        <ul className="mt-4 space-y-1 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
          {data.warnings.map((warning, index) => (
            <li key={index}>⚠ {warning}</li>
          ))}
        </ul>
      )}
      {hasClassifications && !classifying && (
        <>
          <EstimateView key={`estimate-${codesVersion}`} data={data} shipmentId={shipmentId} documentId={documentId} />
          <ChecklistView key={`checklist-${codesVersion}`} data={data} shipmentId={shipmentId} documentId={documentId} />
        </>
      )}
    </div>
  );
}
