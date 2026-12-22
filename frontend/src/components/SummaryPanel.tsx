"use client";

import CountrySelect from "@/components/CountrySelect";
import { Button, Card, cx, ErrorNote, Icon, money } from "@/components/ui";
import { ETHIOPIA, type Checklist, type Country, type Estimate, type ShippingProcess, type WorldEstimate } from "@/lib/api";

interface Props {
  filename: string;
  reference: string | null;
  typedIn: boolean;
  lineCount: number;
  codedCount: number;
  reviewedCount: number;
  /** Of those, codes taken from the invoice rather than confirmed by the user. */
  printedCount: number;
  estimate: Estimate | null;
  /** Duty-only estimate, for a country other than Ethiopia. */
  world: WorldEstimate | null;
  destination: Country;
  onDestination: (country: Country) => void;
  checklist: Checklist | null;
  process: ShippingProcess | null;
  reporting: boolean;
  reportError: string | null;
  onReport: () => void;
  onReset: () => void;
}

function Row({ done, label, detail }: { done: boolean; label: string; detail: string }) {
  return (
    <li className="flex items-start gap-3">
      <span
        className={cx(
          "mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full",
          done ? "bg-emerald-600 text-white" : "ring-1 ring-inset ring-slate-300",
        )}
      >
        {done && <Icon.Check className="h-3 w-3" />}
      </span>
      <span>
        <span className={cx("block text-sm", done ? "text-slate-900" : "text-slate-600")}>{label}</span>
        <span className="block text-xs text-slate-500">{detail}</span>
      </span>
    </li>
  );
}

export default function SummaryPanel(props: Props) {
  const { estimate, world, destination, checklist, process, lineCount, codedCount, reviewedCount, printedCount } = props;
  const ethiopia = destination.code === ETHIOPIA;
  const nextStage = process?.stages.find((stage) => stage.status === "current");
  const prohibited = checklist?.goods.filter((item) => item.kind === "prohibited") ?? [];
  const permits = checklist?.goods.filter((item) => item.kind === "permit") ?? [];

  return (
    <div className="space-y-4 lg:sticky lg:top-20">
      <Card className="overflow-hidden">
        <div className="flex items-center gap-3 border-b border-slate-100 px-5 py-4">
          <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-100 text-slate-500">
            <Icon.File className="h-5 w-5" />
          </span>
          <div className="min-w-0">
            <p className="truncate text-sm font-medium text-slate-900">{props.filename}</p>
            <p className="text-xs text-slate-500">{props.reference ? `Ref. ${props.reference}` : "Shipment"}</p>
          </div>
        </div>

        <div className="flex items-center justify-between gap-2 border-b border-slate-100 px-5 py-3">
          <label htmlFor="summary-destination" className="text-xs text-slate-500">
            Importing into
          </label>
          <CountrySelect
            id="summary-destination"
            value={destination.code}
            onChange={props.onDestination}
            className="max-w-44 rounded-md border border-slate-200 bg-white px-2 py-1 text-sm text-slate-900 focus:border-emerald-600 focus:outline-none"
          />
        </div>

        <div className="border-b border-slate-100 bg-gradient-to-b from-emerald-50 to-white px-5 py-5">
          <p className="text-xs font-medium text-emerald-800">
            {ethiopia ? "Estimated total at customs" : `Estimated duty and VAT in ${destination.name}`}
          </p>
          {!ethiopia ? (
            world ? (
              <>
                <p className="mt-1 text-3xl font-semibold tracking-tight tabular-nums text-slate-900">
                  {money(world.total, 0)}
                  <span className="ml-1 text-base font-medium text-slate-500">{world.currency}</span>
                </p>
                {world.local_total !== null && (
                  <p className="text-sm font-medium tabular-nums text-slate-700">
                    ≈ {money(world.local_total, 0)} {world.local_currency} at today&apos;s rate
                  </p>
                )}
                <p className="mt-1 text-xs text-slate-500">
                  Duty {money(world.duty, 0)} + VAT {world.vat_rate === null ? "not known" : money(world.vat, 0)}
                </p>
              </>
            ) : (
              <p className="mt-1 text-sm text-slate-500">
                {!destination.duty_data
                  ? "No duty data for this country."
                  : codedCount < lineCount
                    ? "Appears once every line has an HS code."
                    : "Calculating…"}
              </p>
            )
          ) : estimate ? (
            <>
              <p className="mt-1 text-3xl font-semibold tracking-tight tabular-nums text-slate-900">
                {money(estimate.total_payable, 0)}
                <span className="ml-1 text-base font-medium text-slate-500">ETB</span>
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Taxes {money(estimate.final_taxes, 0)} + withholding {money(estimate.withholding, 0)}
              </p>
            </>
          ) : (
            <p className="mt-1 text-sm text-slate-500">
              {codedCount < lineCount ? "Appears once every line has an HS code." : "Calculating…"}
            </p>
          )}
        </div>

        {prohibited.length > 0 && (
          <div className="flex items-start gap-2 border-b border-red-100 bg-red-50 px-5 py-3 text-sm text-red-800">
            <Icon.Ban className="mt-0.5 h-4 w-4 shrink-0" />
            <span>
              <span className="font-medium">Prohibited goods:</span> {prohibited.map((item) => item.title).join("; ")}
            </span>
          </div>
        )}

        <ol className="space-y-3 px-5 py-4">
          <Row
            done
            label={props.typedIn ? "Goods typed in" : "Invoice read"}
            detail={`${lineCount} ${props.typedIn ? "item" : "line item"}${lineCount === 1 ? "" : "s"}`}
          />
          <Row done={codedCount === lineCount && lineCount > 0} label="HS codes" detail={`${codedCount} of ${lineCount} coded`} />
          <Row
            done={reviewedCount === lineCount && lineCount > 0}
            label="Codes reviewed"
            detail={
              printedCount
                ? `${reviewedCount} of ${lineCount} confirmed (${printedCount} from the invoice)`
                : `${reviewedCount} of ${lineCount} confirmed by you`
            }
          />
          {ethiopia ? (
            <Row done={estimate !== null} label="Duties and taxes" detail={estimate ? `Rate of ${estimate.rate_date ?? "today"}` : "Not yet"} />
          ) : (
            <Row
              done={world !== null}
              label="Duty and VAT"
              detail={world ? `Rates of ${world.tariff_year ?? "WITS"}` : destination.duty_data ? "Not yet" : "No data"}
            />
          )}
          <Row
            done={checklist !== null}
            label="Documents and permits"
            detail={
              checklist
                ? ethiopia
                  ? `${permits.length} agency permit${permits.length === 1 ? "" : "s"}`
                  : "General list"
                : "Not yet"
            }
          />
          <Row
            done={process !== null && process.done === process.total}
            label="Shipping process"
            detail={
              process
                ? `${process.done} of ${process.total} stages${nextStage ? ` · next: ${nextStage.title.toLowerCase()}` : ""}`
                : "Not yet"
            }
          />
        </ol>

        <div className="space-y-2 border-t border-slate-100 px-5 py-4">
          <Button
            className="w-full"
            variant="dark"
            loading={props.reporting}
            icon={<Icon.Download className="h-4 w-4" />}
            onClick={props.onReport}
            disabled={codedCount === 0}
          >
            Download PDF report
          </Button>
          {props.reportError && <ErrorNote>{props.reportError}</ErrorNote>}
          <Button className="w-full" variant="ghost" icon={<Icon.Plus className="h-4 w-4" />} onClick={props.onReset}>
            New shipment
          </Button>
        </div>
      </Card>
      <p className="px-1 text-xs leading-relaxed text-slate-500">
        {ethiopia
          ? "Estimates only. HS codes must be confirmed by a licensed customs agent; the Ethiopian Customs Commission makes the final assessment."
          : `Estimates only. HS codes must be confirmed by a licensed customs broker; ${destination.name}'s customs makes the final assessment.`}
      </p>
    </div>
  );
}
