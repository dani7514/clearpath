"use client";

import { useEffect, useState } from "react";

import CostHelp from "@/components/CostHelp";
import HsCodePicker from "@/components/HsCodePicker";
import { Button, Card, ErrorNote, Icon } from "@/components/ui";
import { getLatestRates, type ExchangeRate, type ManualInvoice } from "@/lib/api";

const INCOTERMS = ["EXW", "FCA", "FAS", "FOB", "CFR", "CIF", "CPT", "CIP", "DAP", "DPU", "DDP"];

interface Row {
  key: number;
  description: string;
  quantity: string;
  unit: string;
  value: string;
  code: string; // text in the picker
  picked: string | null; // 8-digit code chosen from the list
}

let nextKey = 1;
const emptyRow = (): Row => ({ key: nextKey++, description: "", quantity: "", unit: "pcs", value: "", code: "", picked: null });

function number(text: string): number | null {
  const value = Number(text.replace(/,/g, "").trim());
  return text.trim() !== "" && Number.isFinite(value) ? value : null;
}

/** The 8-digit code for a row: picked from the list, or typed as 8 digits. */
function codeOf(row: Row): string | null {
  if (row.picked) return row.picked;
  const digits = row.code.replace(/\D/g, "");
  return digits.length === 8 && digits === row.code.replace(/[\s.]/g, "") ? digits : null;
}

const input =
  "w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm placeholder:text-slate-400 focus:border-emerald-600 focus:outline-none";

interface Props {
  busy: boolean;
  error: string | null;
  /** `insuranceEtb`: the insurance typed in birr, for the estimate (not part of the invoice). */
  onSubmit: (invoice: ManualInvoice, insuranceEtb: string) => void;
  /** The country the goods are imported into. Outside Ethiopia insurance is in the invoice currency. */
  country?: string;
}

export default function ManualEntry({ busy, error, onSubmit, country = "Ethiopia" }: Props) {
  const ethiopia = country === "Ethiopia";
  const [rates, setRates] = useState<ExchangeRate[]>([]);
  const [currency, setCurrency] = useState("USD");
  const [incoterm, setIncoterm] = useState("FOB");
  const [origin, setOrigin] = useState("");
  const [freight, setFreight] = useState("");
  const [insurance, setInsurance] = useState("");
  const [rows, setRows] = useState<Row[]>(() => [emptyRow()]);
  const [localError, setLocalError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    getLatestRates()
      .then((list) => !cancelled && setRates(list))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  function update(key: number, change: Partial<Row>) {
    setRows((current) => current.map((row) => (row.key === key ? { ...row, ...change } : row)));
  }

  function submit() {
    const filled = rows.filter((row) => row.description.trim() || row.value.trim() || row.code.trim());
    if (filled.length === 0) {
      setLocalError("Add at least one item with a description and a value.");
      return;
    }
    for (const [index, row] of filled.entries()) {
      const value = number(row.value);
      if (row.description.trim().length < 2) return setLocalError(`Item ${index + 1}: describe the goods.`);
      if (value === null || value <= 0) return setLocalError(`Item ${index + 1}: enter the value in ${currency}.`);
      if (row.code.trim() && !codeOf(row)) {
        return setLocalError(`Item ${index + 1}: pick the HS code from the list, or leave it empty for now.`);
      }
      if (row.quantity.trim() && !(number(row.quantity)! > 0)) return setLocalError(`Item ${index + 1}: check the quantity.`);
    }
    setLocalError(null);
    onSubmit({
      currency,
      incoterm: incoterm || null,
      country_of_origin: origin.trim() || null,
      freight_cost: number(freight),
      insurance_cost: ethiopia ? null : number(insurance),
      line_items: filled.map((row) => ({
        description: row.description.trim(),
        quantity: number(row.quantity),
        unit: row.quantity.trim() ? row.unit.trim() || null : null,
        total_price: number(row.value)!,
        hs_code: codeOf(row),
      })),
    }, ethiopia ? insurance.trim() : "");
  }

  const total = rows.reduce((sum, row) => sum + (number(row.value) ?? 0), 0);

  return (
    <Card className="mt-8">
      <div className="border-b border-slate-100 px-5 py-4 sm:px-6">
        <h2 className="font-semibold text-slate-900">Type in your goods</h2>
        <p className="mt-0.5 text-sm text-slate-500">
          No invoice file and no AI: describe each item, its value and HS code. Search the tariff by product name if you
          don&apos;t know the code.
        </p>
      </div>

      <div className="grid gap-4 border-b border-slate-100 px-5 py-4 sm:grid-cols-5 sm:px-6">
        <label className="text-xs text-slate-500">
          Currency
          <select value={currency} onChange={(e) => setCurrency(e.target.value)} className={`${input} mt-1`}>
            {(rates.length ? rates.map((r) => r.currency) : ["USD", "EUR", "CNY", "AED", "GBP"]).map((code) => (
              <option key={code} value={code}>
                {code}
              </option>
            ))}
            <option value="ETB">ETB</option>
          </select>
        </label>
        <label className="text-xs text-slate-500">
          Incoterm
          <select value={incoterm} onChange={(e) => setIncoterm(e.target.value)} className={`${input} mt-1`}>
            {INCOTERMS.map((term) => (
              <option key={term}>{term}</option>
            ))}
          </select>
        </label>
        <label className="text-xs text-slate-500">
          Country of origin
          <input value={origin} onChange={(e) => setOrigin(e.target.value)} placeholder="e.g. China" className={`${input} mt-1`} />
        </label>
        <label className="text-xs text-slate-500">
          Freight ({currency})
          <input value={freight} onChange={(e) => setFreight(e.target.value)} inputMode="decimal" placeholder="0" className={`${input} mt-1`} />
        </label>
        <label className="text-xs text-slate-500">
          Insurance ({ethiopia ? "ETB" : currency})
          <input value={insurance} onChange={(e) => setInsurance(e.target.value)} inputMode="decimal" placeholder="0" className={`${input} mt-1`} />
        </label>
        <CostHelp incoterm={incoterm} country={country} className="sm:col-span-5" />
      </div>

      <div className="px-5 py-4 sm:px-6">
        <div className="hidden grid-cols-[minmax(0,2fr)_5rem_4.5rem_7rem_minmax(0,1.4fr)_2rem] gap-2 pb-2 text-xs font-medium text-slate-500 md:grid">
          <span>Description</span>
          <span>Qty</span>
          <span>Unit</span>
          <span>Value ({currency})</span>
          <span>HS code</span>
          <span />
        </div>
        <ul className="space-y-3 md:space-y-2">
          {rows.map((row, index) => (
            <li
              key={row.key}
              className="grid grid-cols-2 gap-2 rounded-lg bg-slate-50 p-3 md:grid-cols-[minmax(0,2fr)_5rem_4.5rem_7rem_minmax(0,1.4fr)_2rem] md:bg-transparent md:p-0"
            >
              <input
                value={row.description}
                onChange={(e) => update(row.key, { description: e.target.value })}
                placeholder={index === 0 ? "e.g. Smartphones, 128 GB" : "Description"}
                aria-label={`Item ${index + 1} description`}
                className={`${input} col-span-2 md:col-span-1`}
              />
              <input
                value={row.quantity}
                onChange={(e) => update(row.key, { quantity: e.target.value })}
                inputMode="decimal"
                placeholder="Qty"
                aria-label={`Item ${index + 1} quantity`}
                className={input}
              />
              <input
                value={row.unit}
                onChange={(e) => update(row.key, { unit: e.target.value })}
                aria-label={`Item ${index + 1} unit`}
                className={input}
              />
              <input
                value={row.value}
                onChange={(e) => update(row.key, { value: e.target.value })}
                inputMode="decimal"
                placeholder="Value"
                aria-label={`Item ${index + 1} value`}
                className={`${input} text-right tabular-nums`}
              />
              <HsCodePicker
                value={row.code}
                onChange={(text) => update(row.key, { code: text, picked: null })}
                onPick={(code) => update(row.key, { picked: code })}
                placeholder="Search code or product"
                className="col-span-2 md:col-span-1"
              />
              <button
                type="button"
                onClick={() => setRows((current) => (current.length > 1 ? current.filter((r) => r.key !== row.key) : [emptyRow()]))}
                className="justify-self-end rounded-md p-1.5 text-slate-400 hover:bg-slate-100 hover:text-red-600 md:justify-self-center"
                title="Remove this item"
                aria-label={`Remove item ${index + 1}`}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
          <Button
            variant="ghost"
            size="sm"
            icon={<Icon.Plus className="h-4 w-4" />}
            onClick={() => setRows((current) => [...current, emptyRow()])}
            disabled={rows.length >= 50}
          >
            Add item
          </Button>
          <span className="text-sm text-slate-500">
            Goods total <span className="font-medium tabular-nums text-slate-900">{total.toLocaleString("en-US", { maximumFractionDigits: 2 })}</span>{" "}
            {currency}
          </span>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 px-5 py-4 sm:px-6">
        <p className="text-xs text-slate-500">Items without a code can get one on the next page.</p>
        <Button loading={busy} icon={<Icon.Check className="h-4 w-4" />} onClick={submit}>
          Estimate taxes and permits
        </Button>
      </div>
      {(localError || error) && (
        <div className="px-5 pb-4 sm:px-6">
          <ErrorNote>{localError || error}</ErrorNote>
        </div>
      )}
    </Card>
  );
}
