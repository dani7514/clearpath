"use client";

import { useState } from "react";

import { getChecklist, type Checklist, type ChecklistRequirement, type InvoiceData } from "@/lib/api";

const KIND_STYLE: Record<ChecklistRequirement["kind"], { label: string; className: string }> = {
  prohibited: { label: "Prohibited", className: "border-red-300 bg-red-50" },
  permit: { label: "Permit", className: "border-sky-200 bg-white" },
  conformity: { label: "Check", className: "border-amber-200 bg-amber-50/50" },
  note: { label: "Note", className: "border-slate-200 bg-white" },
  document: { label: "Document", className: "border-slate-200 bg-white" },
};

const BADGE: Record<ChecklistRequirement["kind"], string> = {
  prohibited: "bg-red-600 text-white",
  permit: "bg-sky-100 text-sky-800",
  conformity: "bg-amber-100 text-amber-800",
  note: "bg-slate-100 text-slate-700",
  document: "bg-slate-100 text-slate-700",
};

function RequirementCard({ item, data }: { item: ChecklistRequirement; data: InvoiceData }) {
  const style = KIND_STYLE[item.kind];
  return (
    <li className={`rounded-lg border p-3 text-sm ${style.className}`}>
      <div className="flex flex-wrap items-center gap-2">
        <span className={`rounded px-1.5 py-0.5 text-xs font-medium ${BADGE[item.kind]}`}>{style.label}</span>
        <span className="font-medium text-slate-900">{item.title}</span>
        <span className="text-slate-500">· {item.agency}</span>
        {item.confidence !== "high" && (
          <span className="text-xs text-slate-400" title="How sure the rule is">
            ({item.confidence} confidence)
          </span>
        )}
      </div>
      {item.lines.length > 0 && (
        <p className="mt-1 text-xs text-slate-600">
          For:{" "}
          {item.lines.map((index) => `#${index + 1} ${data.line_items[index]?.description ?? ""}`).join("; ")}
        </p>
      )}
      <ul className="mt-2 list-disc space-y-0.5 pl-5 text-slate-700">
        {item.requirements.map((requirement, index) => (
          <li key={index}>{requirement}</li>
        ))}
      </ul>
      {item.note && <p className="mt-1 text-xs text-slate-500">{item.note}</p>}
      {(item.forms.some((form) => form.documents.length > 0) || item.sources.length > 0) && (
        <details className="mt-2 text-xs text-slate-600">
          <summary className="cursor-pointer text-slate-500">Single Window forms and sources</summary>
          {item.forms
            .filter((form) => form.documents.length > 0)
            .map((form) => (
              <div key={form.form_code} className="mt-1">
                <p className="font-medium">{form.form_name}: attach</p>
                <ul className="pl-4">
                  {form.documents.map((document) => (
                    <li key={document.name}>
                      {document.required ? "☑" : "☐"} {document.name}
                      {document.required ? "" : " (if applicable)"}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          <ul className="mt-1 pl-4">
            {item.sources.map((source) => (
              <li key={source.url}>
                <a href={source.url} target="_blank" rel="noreferrer" className="text-sky-700 hover:underline">
                  {source.title}
                </a>
              </li>
            ))}
          </ul>
        </details>
      )}
    </li>
  );
}

interface Props {
  data: InvoiceData;
  shipmentId: string;
  documentId: string;
}

export default function ChecklistView({ data, shipmentId, documentId }: Props) {
  const [checklist, setChecklist] = useState<Checklist | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function load() {
    setBusy(true);
    setError(null);
    try {
      setChecklist(await getChecklist(shipmentId, documentId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not build the checklist.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-6 border-t border-slate-200 pt-4">
      <div className="flex items-center gap-3">
        <h3 className="text-sm font-semibold text-slate-900">Documents and permits</h3>
        <button
          type="button"
          onClick={load}
          disabled={busy}
          className="rounded-lg bg-sky-700 px-3 py-1.5 text-sm font-medium text-white hover:bg-sky-600 disabled:opacity-50"
        >
          {busy ? "Checking…" : checklist ? "Refresh checklist" : "Build checklist"}
        </button>
      </div>
      {error && <p className="mt-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

      {checklist && (
        <div className="mt-3 space-y-4">
          <section>
            <h4 className="text-xs font-medium uppercase tracking-wide text-slate-500">For these goods</h4>
            {checklist.goods.length === 0 ? (
              <p className="mt-1 text-sm text-slate-600">
                No agency permits found for these HS codes. The general documents below still apply.
              </p>
            ) : (
              <ul className="mt-2 space-y-2">
                {checklist.goods.map((item) => (
                  <RequirementCard key={item.id} item={item} data={data} />
                ))}
              </ul>
            )}
            {checklist.unclassified_lines.length > 0 && (
              <p className="mt-2 text-sm text-amber-800">
                Lines without an HS code were not checked:{" "}
                {checklist.unclassified_lines.map((index) => `#${index + 1}`).join(", ")}
              </p>
            )}
          </section>
          <section>
            <h4 className="text-xs font-medium uppercase tracking-wide text-slate-500">For every import</h4>
            <ul className="mt-2 space-y-2">
              {checklist.general.map((item) => (
                <RequirementCard key={item.id} item={item} data={data} />
              ))}
            </ul>
          </section>
          <p className="text-xs text-slate-500">{checklist.disclaimer}</p>
        </div>
      )}
    </div>
  );
}
