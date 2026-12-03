"use client";

import { useState } from "react";

import { clearHsCodeReview, reviewHsCode, type LineClassification } from "@/lib/api";

export function formatCode(code: string): string {
  return code.length === 8 ? `${code.slice(0, 4)}.${code.slice(4, 6)}.${code.slice(6)}` : code;
}

const CONFIDENCE_STYLE = {
  high: "bg-emerald-100 text-emerald-800",
  medium: "bg-amber-100 text-amber-800",
  low: "bg-red-100 text-red-800",
};

interface Props {
  shipmentId: string;
  documentId: string;
  index: number;
  line: LineClassification | undefined;
  printedCode: string | null;
  onToggleDetails: () => void;
  onChanged: () => void;
}

export default function HsCodeCell({ shipmentId, documentId, index, line, printedCode, onToggleDetails, onChanged }: Props) {
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const suggestion = line?.result ?? null;
  const review = line?.review ?? null;

  function startEditing() {
    setValue(review?.hs_code ?? suggestion?.hs_code ?? printedCode?.replace(/\D/g, "") ?? "");
    setError(null);
    setEditing(true);
  }

  async function save() {
    setBusy(true);
    setError(null);
    try {
      await reviewHsCode(shipmentId, documentId, index, value);
      setEditing(false);
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save.");
    } finally {
      setBusy(false);
    }
  }

  async function undo() {
    setBusy(true);
    try {
      await clearHsCodeReview(shipmentId, documentId, index);
      onChanged();
    } finally {
      setBusy(false);
    }
  }

  if (editing) {
    return (
      <div className="flex flex-col gap-1">
        <div className="flex items-center gap-1">
          <input
            autoFocus
            value={value}
            onChange={(e) => setValue(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") save();
              if (e.key === "Escape") setEditing(false);
            }}
            placeholder="8-digit code"
            className="w-28 rounded border border-slate-300 px-1.5 py-0.5 font-mono text-sm"
          />
          <button type="button" onClick={save} disabled={busy} className="text-xs font-medium text-emerald-700">
            Save
          </button>
          <button type="button" onClick={() => setEditing(false)} className="text-xs text-slate-500">
            Cancel
          </button>
        </div>
        {error && <span className="max-w-56 whitespace-normal text-xs text-red-700">{error}</span>}
      </div>
    );
  }

  return (
    <div className="flex items-center gap-1.5">
      {review ? (
        <>
          <span className="font-mono">{formatCode(review.hs_code)}</span>
          <span
            className="rounded bg-sky-100 px-1.5 py-0.5 text-xs text-sky-800"
            title={
              suggestion && suggestion.hs_code !== review.hs_code
                ? `AI suggested ${formatCode(suggestion.hs_code)}`
                : "Confirmed by you"
            }
          >
            {suggestion && suggestion.hs_code !== review.hs_code ? "changed" : "confirmed"}
          </span>
        </>
      ) : suggestion ? (
        <button type="button" onClick={onToggleDetails} className="inline-flex items-center gap-1.5 hover:underline" title="Show reasoning">
          <span className="font-mono">{formatCode(suggestion.hs_code)}</span>
          <span className={`rounded px-1.5 py-0.5 text-xs ${CONFIDENCE_STYLE[suggestion.confidence]}`}>
            {suggestion.confidence}
          </span>
        </button>
      ) : line?.error ? (
        <span className="text-xs text-red-700" title={line.error}>
          failed
        </span>
      ) : (
        <span className="text-slate-400">{printedCode ?? "—"}</span>
      )}
      {suggestion && !review && (
        <button
          type="button"
          onClick={() => reviewHsCode(shipmentId, documentId, index, suggestion.hs_code).then(onChanged)}
          className="text-xs text-emerald-700 hover:underline"
          title="Confirm this code"
        >
          ✓
        </button>
      )}
      <button type="button" onClick={startEditing} className="text-xs text-slate-500 hover:underline" title="Set the code">
        edit
      </button>
      {review && (
        <button type="button" onClick={undo} disabled={busy} className="text-xs text-slate-500 hover:underline" title="Go back to the AI suggestion">
          undo
        </button>
      )}
    </div>
  );
}
