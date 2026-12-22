"use client";

import CostHelp from "@/components/CostHelp";
import type { CostInputs } from "@/components/TaxesCard";
import { Button, Card, cx, ErrorNote, Icon, money, StepHeader, type StepState } from "@/components/ui";
import { cleanAmount, type WorldEstimate } from "@/lib/api";

interface Props {
  state: StepState;
  country: string;
  currency: string;
  inputs: CostInputs;
  onInputs: (inputs: CostInputs) => void;
  estimate: WorldEstimate | null;
  busy: boolean;
  error: string | null;
  blocked: string | null;
  onRecalculate: () => void;
}

/** Duty and VAT for a country other than Ethiopia, in the invoice currency: duty from the WITS tariff, VAT at the
 * country's standard rate. */
export default function WorldDutyCard(props: Props) {
  const { state, country, currency, inputs, onInputs, estimate, busy, error, blocked, onRecalculate } = props;
  const stale =
    estimate !== null &&
    (Number(estimate.freight) !== Number(cleanAmount(inputs.freight) ?? 0) ||
      (cleanAmount(inputs.insurance) !== undefined && Number(estimate.insurance) !== Number(cleanAmount(inputs.insurance))) ||
      (estimate.incoterm ?? "") !== inputs.incoterm.toUpperCase());
  const input = "w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm tabular-nums focus:border-emerald-600 focus:outline-none";

  return (
    <Card>
      <StepHeader
        number={2}
        state={state}
        title={`Duty and VAT in ${country}`}
        description={
          blocked ??
          `Duty from ${country}'s tariff as reported to the World Bank, and VAT at the standard rate. Excise and other import taxes are not included.`
        }
      />
      {!blocked && (
        <div className="px-5 py-4 sm:px-6">
          <div className="grid items-end gap-3 sm:grid-cols-[1fr_1fr_8rem_auto]">
            <label className="grid gap-1">
              <span className="text-xs font-medium text-slate-500">Freight ({currency})</span>
              <input className={input} inputMode="decimal" value={inputs.freight} placeholder="0"
                onChange={(e) => onInputs({ ...inputs, freight: e.target.value })} />
            </label>
            <label className="grid gap-1">
              <span className="text-xs font-medium text-slate-500">Insurance ({currency})</span>
              <input className={input} inputMode="decimal" value={inputs.insurance} placeholder="0"
                onChange={(e) => onInputs({ ...inputs, insurance: e.target.value })} />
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
          {busy && !estimate && (
            <p className="mt-2 text-xs text-slate-500">
              Getting {country}&apos;s tariff from the World Bank: the first time takes up to a minute.
            </p>
          )}
          <CostHelp incoterm={inputs.incoterm} country={country} className="mt-3" />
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
              <p className="text-xs font-medium text-slate-500">Customs value ({estimate.valuation_basis})</p>
              <p className="mt-1 text-xl font-semibold tabular-nums text-slate-900">
                {money(estimate.customs_value)} <span className="text-sm font-normal text-slate-500">{estimate.currency}</span>
              </p>
              <p className="mt-0.5 text-xs text-slate-500">
                {estimate.valuation_basis === "FOB"
                  ? `${country} values goods at the export price: freight and insurance are not added`
                  : `Goods ${money(estimate.goods_value)} + freight ${money(estimate.freight)} + insurance ${money(estimate.insurance)}`}
              </p>
            </div>
            <div className="bg-white px-5 py-4 sm:px-6">
              <p className="text-xs font-medium text-slate-500">Duty and VAT</p>
              <p className="mt-1 text-xl font-semibold tabular-nums text-slate-900">
                {money(estimate.duty)} <span className="text-sm font-normal text-slate-500">+</span> {money(estimate.vat)}
              </p>
              <p className="mt-0.5 text-xs text-slate-500">
                {estimate.vat_rate === null ? "VAT rate not known" : `VAT ${Number(estimate.vat_rate)}% on ${estimate.vat_base_rule}`}
                {estimate.tariff_year ? ` · duty rates of ${estimate.tariff_year}` : ""}
              </p>
            </div>
            <div className="bg-emerald-50 px-5 py-4 sm:px-6">
              <p className="text-xs font-medium text-emerald-800">Total to pay at customs</p>
              <p className="mt-1 text-xl font-semibold tabular-nums text-emerald-900">
                {money(estimate.total)} <span className="text-sm font-normal text-emerald-700">{estimate.currency}</span>
              </p>
              {estimate.local_total !== null && (
                <p className="mt-0.5 text-sm font-medium tabular-nums text-emerald-900">
                  ≈ {money(estimate.local_total)} {estimate.local_currency}
                </p>
              )}
              <p className="mt-0.5 text-xs text-emerald-800/70">Excise and other taxes at import not included</p>
            </div>
          </div>

          {estimate.local_rate !== null && (
            <p className="flex items-start gap-2 border-b border-slate-100 px-5 py-3 text-xs text-slate-600 sm:px-6">
              <Icon.Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" />
              <span>
                In {estimate.local_currency}: duty {money(estimate.local_duty ?? "0")} + VAT{" "}
                {money(estimate.local_vat ?? "0")} = {money(estimate.local_total ?? "0")}, at 1 {estimate.currency} ={" "}
                {Number(estimate.local_rate).toLocaleString("en-US", { maximumFractionDigits: 4 })}{" "}
                {estimate.local_currency}, today&apos;s market rate ({estimate.local_rate_date}). Customs converts at
                its own official rate, which can differ slightly.
              </span>
            </p>
          )}

          <p className="px-5 pt-3 text-xs text-slate-500 sm:hidden">Swipe the table sideways to see every column.</p>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-right text-xs font-medium text-slate-500">
                  <th className="py-2.5 pl-5 pr-2 text-left sm:pl-6">Item</th>
                  <th className="px-2 py-2.5">Customs value</th>
                  <th className="px-2 py-2.5">Duty rate</th>
                  <th className="px-2 py-2.5">Duty</th>
                  <th className="px-2 py-2.5">VAT</th>
                  <th className="py-2.5 pl-2 pr-5 sm:pr-6">Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {estimate.lines.map((line) => (
                  <tr key={line.index} className="text-right tabular-nums">
                    <td className="max-w-72 py-2.5 pl-5 pr-2 text-left sm:pl-6">
                      <span className="block truncate text-slate-900">{line.description}</span>
                      <span className="font-mono text-xs text-slate-500">
                        {line.hs_code.slice(0, 4)}.{line.hs_code.slice(4)}
                      </span>
                      {line.note && <span className="block text-xs text-amber-700">{line.note}</span>}
                    </td>
                    <td className="px-2 py-2.5 text-slate-600">{money(line.customs_value)}</td>
                    <td className="px-2 py-2.5 text-slate-900">{line.rate === null ? "—" : `${Number(line.rate)}%`}</td>
                    <td className="px-2 py-2.5 text-slate-900">{money(line.duty)}</td>
                    <td className="px-2 py-2.5 text-slate-900">{money(line.vat)}</td>
                    <td className="py-2.5 pl-2 pr-5 font-medium text-slate-900 sm:pr-6">{money(line.total)}</td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr className="border-t border-slate-200 text-right font-medium tabular-nums text-slate-900">
                  <td className="py-2.5 pl-5 pr-2 text-left sm:pl-6">Total ({estimate.currency})</td>
                  <td className="px-2 py-2.5">{money(estimate.customs_value)}</td>
                  <td className="px-2 py-2.5" />
                  <td className="px-2 py-2.5">{money(estimate.duty)}</td>
                  <td className="px-2 py-2.5">{money(estimate.vat)}</td>
                  <td className="py-2.5 pl-2 pr-5 sm:pr-6">{money(estimate.total)}</td>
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
              <li>
                Duty rates:{" "}
                <a href={estimate.source_url} target="_blank" rel="noreferrer" className="underline hover:text-slate-700">
                  {estimate.source_title}
                </a>
              </li>
              {estimate.vat_source_url && (
                <li>
                  VAT rates:{" "}
                  <a href={estimate.vat_source_url} target="_blank" rel="noreferrer" className="underline hover:text-slate-700">
                    {estimate.vat_source_title}
                  </a>
                </li>
              )}
            </ul>
          </details>
        </>
      )}
    </Card>
  );
}
