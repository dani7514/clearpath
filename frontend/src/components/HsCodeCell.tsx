"use client";

import { useState } from "react";

import HsCodePicker from "@/components/HsCodePicker";
import { Badge, cx, formatCode, Icon, Spinner } from "@/components/ui";
import { clearHsCodeReview, fromInvoice as isFromInvoice, PRINTED_OTHER_NOTE, reviewHsCode, type LineClassification } from "@/lib/api";

const CONFIDENCE_TONE = { high: "green", medium: "amber", low: "red" } as const;

interface Props {
  shipmentId: string;
  documentId: string;
  index: number;
  line: LineClassification | undefined;
  printedCode: string | null;
  open: boolean;
  onToggle: () => void;
  onChanged: () => void;
}

export default function HsCodeCell({ shipmentId, documentId, index, line, printedCode, open, onToggle, onChanged }: Props) {
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const suggestion = line?.result ?? null;
  const review = line?.review ?? null;
  const changed = review && suggestion && suggestion.hs_code !== review.hs_code;
  const fromInvoice = isFromInvoice(review?.note);
  const otherLine = review?.note === PRINTED_OTHER_NOTE;
  const printedDigits = printedCode?.replace(/\D/g, "") ?? "";

  async function act(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      setEditing(false);
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save.");
    } finally {
      setBusy(false);
    }
  }

  if (editing) {
    return (
      <div className="flex flex-col items-start gap-1">
        <div className="flex items-center gap-1">
          <HsCodePicker
            autoFocus
            value={value}
            onChange={setValue}
            onPick={(code) => act(() => reviewHsCode(shipmentId, documentId, index, code))}
            onCancel={() => setEditing(false)}
            className="w-56"
          />
          <button
            type="button"
            onClick={() => act(() => reviewHsCode(shipmentId, documentId, index, value))}
            disabled={busy}
            className="rounded-md bg-emerald-700 px-2 py-1 text-xs font-medium text-white hover:bg-emerald-800"
          >
            {busy ? <Spinner className="h-3.5 w-3.5" /> : "Save"}
          </button>
          <button type="button" onClick={() => setEditing(false)} className="px-1 text-xs text-slate-500 hover:text-slate-900">
            Cancel
          </button>
        </div>
        {error && <span className="max-w-60 whitespace-normal text-xs text-red-700">{error}</span>}
      </div>
    );
  }

  const code = review?.hs_code ?? suggestion?.hs_code ?? null;

  return (
    <div className="flex items-center gap-2">
      {code ? (
        <button
          type="button"
          onClick={suggestion ? onToggle : undefined}
          className={cx(
            "inline-flex items-center gap-1 font-mono text-sm text-slate-900",
            suggestion && "hover:text-emerald-700",
          )}
          title={suggestion ? "Show the reasoning" : undefined}
        >
          {formatCode(code)}
          {suggestion && <Icon.Chevron className={cx("h-3.5 w-3.5 text-slate-400 transition", open && "rotate-180")} />}
        </button>
      ) : line?.error ? (
        <Badge tone="red" title={line.error}>
          Not classified
        </Badge>
      ) : (
        <span
          className="text-sm text-slate-400"
          title={printedCode ? "Printed on the invoice, but it fits more than one Ethiopian tariff line: pick one" : undefined}
        >
          {printedCode ? `${printedCode} · pick one` : "—"}
        </span>
      )}

      {review && fromInvoice ? (
        <Badge
          tone={otherLine ? "amber" : "neutral"}
          title={
            (otherLine
              ? `Printed on the invoice as ${printedCode ?? "this code"}, which fits more than one Ethiopian line. ` +
                `The "Other" line was taken because the narrower lines name specific goods: check it with the pencil`
              : `Printed on the invoice as ${printedCode ?? "this code"}`) +
            (changed ? `; AI suggested ${formatCode(suggestion!.hs_code)}` : "")
          }
        >
          {changed ? "Invoice ≠ AI" : otherLine ? "From invoice · check" : "From invoice"}
        </Badge>
      ) : review ? (
        <Badge tone="blue" title={changed ? `AI suggested ${formatCode(suggestion!.hs_code)}` : "Confirmed by you"}>
          {changed ? "Changed" : "Confirmed"}
        </Badge>
      ) : suggestion ? (
        <Badge tone={CONFIDENCE_TONE[suggestion.confidence]} title="AI confidence">
          {suggestion.confidence}
        </Badge>
      ) : null}

      <span className="ml-auto flex items-center gap-0.5">
        {suggestion && !review && (
          <button
            type="button"
            onClick={() => act(() => reviewHsCode(shipmentId, documentId, index, suggestion.hs_code))}
            disabled={busy}
            className="rounded-md p-1 text-emerald-700 hover:bg-emerald-50"
            title="Confirm this code"
            aria-label="Confirm this code"
          >
            {busy ? <Spinner className="h-4 w-4" /> : <Icon.Check className="h-4 w-4" />}
          </button>
        )}
        <button
          type="button"
          onClick={() => {
            // A printed code that fits several lines: list its 6-digit subheading's lines.
            setValue(code ?? printedDigits.slice(0, 6));
            setError(null);
            setEditing(true);
          }}
          className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          title={code ? "Change the code" : "Enter a code"}
          aria-label="Edit HS code"
        >
          <Icon.Pencil className="h-4 w-4" />
        </button>
        {review && (
          <button
            type="button"
            onClick={() => act(() => clearHsCodeReview(shipmentId, documentId, index))}
            disabled={busy}
            className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
            title={suggestion ? "Go back to the AI suggestion" : "Remove this code"}
            aria-label="Undo review"
          >
            <Icon.Undo className="h-4 w-4" />
          </button>
        )}
      </span>
    </div>
  );
}
