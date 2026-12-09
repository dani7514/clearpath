"use client";

import { Button, Card, cx, ErrorNote, Icon, money } from "@/components/ui";
import type { Checklist, Estimate, ShippingProcess } from "@/lib/api";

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
  const { estimate, checklist, process, lineCount, codedCount, reviewedCount, printedCount } = props;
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

        <div className="border-b border-slate-100 bg-gradient-to-b from-emerald-50 to-white px-5 py-5">
          <p className="text-xs font-medium text-emerald-800">Estimated total at customs</p>
          {estimate ? (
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
          <Row done={estimate !== null} label="Duties and taxes" detail={estimate ? `Rate of ${estimate.rate_date ?? "today"}` : "Not yet"} />
          <Row
            done={checklist !== null}
            label="Documents and permits"
            detail={checklist ? `${permits.length} agency permit${permits.length === 1 ? "" : "s"}` : "Not yet"}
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
        Estimates only. HS codes must be confirmed by a licensed customs agent; the Ethiopian Customs Commission makes
        the final assessment.
      </p>
    </div>
  );
}
