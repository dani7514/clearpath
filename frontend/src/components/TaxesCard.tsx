"use client";

import { Fragment, useState } from "react";

import CostHelp from "@/components/CostHelp";
import { Button, Card, cx, ErrorNote, formatCode, Icon, money, amount, StepHeader, type StepState } from "@/components/ui";
import { cleanAmount, type Estimate } from "@/lib/api";

export interface CostInputs {
  freight: string; // external freight
  internalFreight: string;
  otherCosts: string;
  deductions: string;
  insurance: string;
  incoterm: string;
}

const TAX_ORDER = ["duty", "excise", "surtax", "social_welfare_levy", "vat", "withholding"] as const;
const SHORT: Record<string, string> = {
  duty: "Duty",
  excise: "Excise",
  vat: "VAT",
  surtax: "Surtax",
  social_welfare_levy: "Levy",
  withholding: "Withholding",
};

interface Props {
  state: StepState;
  currency: string;
  inputs: CostInputs;
  onInputs: (inputs: CostInputs) => void;
  estimate: Estimate | null;
  busy: boolean;
  error: string | null;
  blocked: string | null; // why it can't run yet
  onRecalculate: () => void;
}

/** The eCMS valuation note: freight and other costs in the invoice currency, insurance in birr, two decimals. */
function ValuationNoteTable({ estimate }: { estimate: Estimate }) {
  const note = estimate.valuation;
  const rows: [string, string, string][] = [
    ["Invoice value", note.invoice_value, estimate.currency],
    ["External freight", note.external_freight, estimate.currency],
    ["Internal freight", note.internal_freight, estimate.currency],
    ["Insurance", note.insurance, "ETB"],
    ["Other costs", note.other_costs, estimate.currency],
    ["Deductions", note.deductions, estimate.currency],
    ["Total costs", note.total_costs, "ETB"],
  ];
  return (
    <div className="border-b border-slate-100 px-5 py-4 sm:px-6">
      <p className="text-xs font-medium text-slate-500">Valuation note</p>
      <dl className="mt-2 grid gap-x-8 gap-y-1 text-sm sm:grid-cols-2">
        {rows.map(([label, value, currency]) => (
          <div key={label} className="flex items-baseline justify-between gap-4">
            <dt className="text-slate-600">{label}</dt>
            <dd className="tabular-nums text-slate-900">
              {money(value)} <span className="text-xs text-slate-500">{currency}</span>
            </dd>
          </div>
        ))}
        <div className="flex items-baseline justify-between gap-4 font-medium">
          <dt className="text-slate-900">Customs value (CIF)</dt>
          <dd className="tabular-nums text-slate-900">
            {money(note.customs_value)} <span className="text-xs font-normal text-slate-500">ETB</span>
          </dd>
        </div>
      </dl>
    </div>
  );
}

export default function TaxesCard({ state, currency, inputs, onInputs, estimate, busy, error, blocked, onRecalculate }: Props) {
  const [open, setOpen] = useState<number | null>(null);
  const stale =
    estimate !== null &&
    (Number(estimate.freight) !== Number(cleanAmount(inputs.freight) ?? 0) ||
      Number(estimate.internal_freight ?? 0) !== Number(cleanAmount(inputs.internalFreight) ?? 0) ||
      Number(estimate.other_costs ?? 0) !== Number(cleanAmount(inputs.otherCosts) ?? 0) ||
      Number(estimate.deductions ?? 0) !== Number(cleanAmount(inputs.deductions) ?? 0) ||
      (cleanAmount(inputs.insurance) !== undefined && Number(estimate.insurance) !== Number(cleanAmount(inputs.insurance))) ||
      (estimate.incoterm ?? "") !== inputs.incoterm.toUpperCase());

  const input = "w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm tabular-nums focus:border-emerald-600 focus:outline-none";

  return (
    <Card>
      <StepHeader
        number={2}
        state={state}
        title="Duties and taxes"
        description={
          blocked ?? "Computed line by line from the official rates. Click a line to see the calculation."
        }
      />

      {!blocked && (
        <div className="px-5 py-4 sm:px-6">
          <div className="grid items-end gap-3 sm:grid-cols-2 lg:grid-cols-[1fr_1fr_1fr_1fr_1fr_6rem_auto]">
            <label className="grid gap-1">
              <span className="text-xs font-medium text-slate-500">External freight ({currency})</span>
              <input className={input} inputMode="decimal" value={inputs.freight} placeholder="0"
                onChange={(e) => onInputs({ ...inputs, freight: e.target.value })} />
            </label>
            <label className="grid gap-1">
              <span className="text-xs font-medium text-slate-500">Internal freight ({currency})</span>
              <input className={input} inputMode="decimal" value={inputs.internalFreight} placeholder="0"
                onChange={(e) => onInputs({ ...inputs, internalFreight: e.target.value })} />
            </label>
            <label className="grid gap-1">
              <span className="text-xs font-medium text-slate-500">Insurance (ETB)</span>
              <input className={input} inputMode="decimal" value={inputs.insurance} placeholder="0"
                onChange={(e) => onInputs({ ...inputs, insurance: e.target.value })} />
            </label>
            <label className="grid gap-1">
              <span className="text-xs font-medium text-slate-500">Other costs ({currency})</span>
              <input className={input} inputMode="decimal" value={inputs.otherCosts} placeholder="0"
                onChange={(e) => onInputs({ ...inputs, otherCosts: e.target.value })} />
            </label>
            <label className="grid gap-1">
              <span className="text-xs font-medium text-slate-500">Deductions ({currency})</span>
              <input className={input} inputMode="decimal" value={inputs.deductions} placeholder="0"
                onChange={(e) => onInputs({ ...inputs, deductions: e.target.value })} />
            </label>
            <label className="grid gap-1">
              <span className="text-xs font-medium text-slate-500">Incoterm</span>
              <input className={cx(input, "uppercase")} value={inputs.incoterm} placeholder="CIF"
                onChange={(e) => onInputs({ ...inputs, incoterm: e.target.value })} />
            </label>
            <Button variant={stale || !estimate ? "primary" : "secondary"} loading={busy} onClick={onRecalculate}>
              {estimate ? "Recalculate" : "Calculate"}
            </Button>
          </div>
          {stale && <p className="mt-2 text-xs text-amber-700">Values changed: recalculate to update the estimate.</p>}
          <CostHelp incoterm={inputs.incoterm} className="mt-3" />
          <p className="mt-2 text-xs text-slate-500">
            Internal freight: transport from the port of entry (e.g. Djibouti) to the customs station in Ethiopia.
            Other costs: anything else the buyer pays for the goods to arrive, such as loading, handling or buying
            commission. Deductions: amounts in the price that are not part of the customs value, such as a discount
            or transport after import. Leave them empty if there are none.
          </p>
          {error && (
            <div className="mt-3">
              <ErrorNote>{error}</ErrorNote>
            </div>
          )}
        </div>
      )}

      {estimate && !blocked && (
        <>
          <div className="grid gap-px border-y border-slate-100 bg-slate-100 sm:grid-cols-3">
            <div className="bg-white px-5 py-4 sm:px-6">
              <p className="text-xs font-medium text-slate-500">Customs value (CIF)</p>
              <p className="mt-1 text-xl font-semibold tabular-nums text-slate-900">{money(estimate.cif_etb)} <span className="text-sm font-normal text-slate-500">ETB</span></p>
              <p className="mt-0.5 text-xs text-slate-500">
                {amount(estimate.cif_foreign)} {estimate.currency} × {Number(estimate.exchange_rate).toFixed(4)}
                {Number(estimate.insurance) > 0 ? ` + insurance ${money(estimate.insurance)} ETB` : ""}
                {estimate.rate_date ? ` · rate of ${estimate.rate_date}` : ""}
              </p>
            </div>
            <div className="bg-white px-5 py-4 sm:px-6">
              <p className="text-xs font-medium text-slate-500">Taxes</p>
              <p className="mt-1 text-xl font-semibold tabular-nums text-slate-900">{money(estimate.final_taxes)} <span className="text-sm font-normal text-slate-500">ETB</span></p>
              <p className="mt-0.5 text-xs text-slate-500">+ {money(estimate.withholding)} withholding (creditable)</p>
            </div>
            <div className="bg-emerald-50 px-5 py-4 sm:px-6">
              <p className="text-xs font-medium text-emerald-800">Total to pay at customs</p>
              <p className="mt-1 text-xl font-semibold tabular-nums text-emerald-900">{money(estimate.total_payable)} <span className="text-sm font-normal text-emerald-700">ETB</span></p>
              <p className="mt-0.5 text-xs text-emerald-800/70">
                {Number(estimate.cif_etb) > 0
                  ? `${Math.round((Number(estimate.total_payable) / Number(estimate.cif_etb)) * 100)}% of the customs value`
                  : ""}
              </p>
            </div>
          </div>

          <ValuationNoteTable estimate={estimate} />

          <p className="px-5 pt-3 text-xs text-slate-500 sm:hidden">Swipe the table sideways to see every column.</p>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-right text-xs font-medium text-slate-500">
                  <th className="py-2.5 pl-5 pr-2 text-left sm:pl-6">Item</th>
                  <th className="px-2 py-2.5">CIF</th>
                  {TAX_ORDER.map((code) => (
                    <th key={code} className="px-2 py-2.5">{SHORT[code]}</th>
                  ))}
                  <th className="py-2.5 pl-2 pr-5 sm:pr-6">Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {estimate.lines.map((line) => {
                  const byCode = Object.fromEntries(line.taxes.map((tax) => [tax.code, tax]));
                  return (
                    <Fragment key={line.index}>
                      <tr
                        onClick={() => setOpen(open === line.index ? null : line.index)}
                        className="cursor-pointer text-right tabular-nums hover:bg-slate-50"
                      >
                        <td className="max-w-56 py-2.5 pl-5 pr-2 text-left sm:pl-6">
                          <span className="flex items-center gap-1.5">
                            <Icon.Chevron className={cx("h-3.5 w-3.5 shrink-0 text-slate-400 transition", open === line.index && "rotate-180")} />
                            <span className="truncate text-slate-900">{line.description}</span>
                          </span>
                          <span className="ml-5 font-mono text-xs text-slate-500">{formatCode(line.hs_code)}</span>
                        </td>
                        <td className="px-2 py-2.5 text-slate-600">{money(line.cif_etb, 0)}</td>
                        {TAX_ORDER.map((code) => (
                          <td key={code} className={cx("px-2 py-2.5", byCode[code] && Number(byCode[code].amount) > 0 ? "text-slate-900" : "text-slate-300")}>
                            {byCode[code] ? money(byCode[code].amount, 0) : "—"}
                          </td>
                        ))}
                        <td className="py-2.5 pl-2 pr-5 font-medium text-slate-900 sm:pr-6">{money(line.total_payable, 0)}</td>
                      </tr>
                      {open === line.index && (
                        <tr>
                          <td colSpan={TAX_ORDER.length + 3} className="px-5 pb-4 sm:px-6">
                            <div className="rounded-xl bg-slate-50 p-4 text-xs ring-1 ring-inset ring-slate-200">
                              <p className="text-slate-600">
                                CIF = ({amount(line.value)} + freight {amount(line.freight_share)}
                                {Number(line.internal_freight_share) > 0 ? ` + internal freight ${amount(line.internal_freight_share)}` : ""}
                                {Number(line.other_costs_share) > 0 ? ` + other costs ${amount(line.other_costs_share)}` : ""}
                                {Number(line.deductions_share) > 0 ? ` − deductions ${amount(line.deductions_share)}` : ""}) {estimate.currency} ×{" "}
                                {Number(estimate.exchange_rate).toFixed(4)} + insurance {money(line.insurance_share)} ETB ={" "}
                                <span className="font-medium text-slate-900">{money(line.cif_etb)} ETB</span>
                              </p>
                              <table className="mt-2 w-full">
                                <tbody>
                                  {line.taxes.map((tax) => (
                                    <tr key={tax.code}>
                                      <td className="py-0.5 pr-3 text-slate-900">{tax.name}</td>
                                      <td className="py-0.5 pr-3 text-slate-500">
                                        {tax.formula} = {money(tax.base)} × {Number(tax.rate)}%
                                      </td>
                                      <td className="py-0.5 text-right font-medium tabular-nums text-slate-900">{money(tax.amount)}</td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
              <tfoot>
                <tr className="border-t border-slate-200 text-right font-medium tabular-nums text-slate-900">
                  <td className="py-2.5 pl-5 pr-2 text-left sm:pl-6">Total (ETB)</td>
                  <td className="px-2 py-2.5">{money(estimate.cif_etb, 0)}</td>
                  {TAX_ORDER.map((code) => {
                    const total = estimate.totals.find((t) => t.code === code);
                    return <td key={code} className="px-2 py-2.5">{total ? money(total.amount, 0) : "—"}</td>;
                  })}
                  <td className="py-2.5 pl-2 pr-5 sm:pr-6">{money(estimate.total_payable, 0)}</td>
                </tr>
              </tfoot>
            </table>
          </div>

          {estimate.warnings.length > 0 && (
            <ul className="space-y-1.5 border-t border-slate-100 px-5 py-4 text-sm text-amber-900 sm:px-6">
              {estimate.warnings.map((warning, index) => (
                <li key={index} className="flex items-start gap-2">
                  <Icon.Alert className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                  {warning}
                </li>
              ))}
            </ul>
          )}
          <details className="border-t border-slate-100 px-5 py-3 text-xs text-slate-500 sm:px-6">
            <summary className="cursor-pointer font-medium hover:text-slate-700">How this is calculated</summary>
            <ul className="mt-2 list-disc space-y-0.5 pl-4">
              {estimate.assumptions.map((assumption, index) => (
                <li key={index}>{assumption}</li>
              ))}
            </ul>
          </details>
        </>
      )}
    </Card>
  );
}
