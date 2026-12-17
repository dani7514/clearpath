"use client";

import { Fragment, useState } from "react";

import HsCodeCell from "@/components/HsCodeCell";
import { amount, Badge, Button, Card, ErrorNote, Field, formatCode, Icon, StepHeader, type StepState } from "@/components/ui";
import { fromInvoice as isFromInvoice, PRINTED_OTHER_NOTE, type Classification, type InvoiceData, type LineClassification } from "@/lib/api";

function Reasoning({ result }: { result: Classification }) {
  return (
    <div className="grid gap-4 rounded-xl bg-slate-50 p-4 text-sm ring-1 ring-inset ring-slate-200 lg:grid-cols-[1fr_16rem]">
      <div className="space-y-3">
        <div>
          <p className="font-mono text-sm font-medium text-slate-900">{formatCode(result.hs_code)}</p>
          <p className="text-slate-600">{result.tariff_description}</p>
        </div>
        <p className="leading-relaxed text-slate-700">{result.reasoning}</p>
        {result.alternatives.length > 0 && (
          <div>
            <p className="text-xs font-medium text-slate-500">Also considered</p>
            <ul className="mt-1 space-y-1">
              {result.alternatives.map((alternative) => (
                <li key={alternative.hs_code} className="text-slate-600">
                  <span className="font-mono text-slate-900">{formatCode(alternative.hs_code)}</span> —{" "}
                  {alternative.reason_rejected}
                </li>
              ))}
            </ul>
          </div>
        )}
        {result.questions.length > 0 && (
          <div className="rounded-lg bg-amber-50 p-3 text-amber-900 ring-1 ring-inset ring-amber-200">
            <p className="text-xs font-medium">Check before confirming</p>
            <ul className="mt-1 list-disc space-y-0.5 pl-4">
              {result.questions.map((question, index) => (
                <li key={index}>{question}</li>
              ))}
            </ul>
          </div>
        )}
      </div>
      <div className="space-y-3 text-xs text-slate-600">
        <dl className="grid grid-cols-2 gap-x-3 gap-y-1.5 rounded-lg bg-white p-3 ring-1 ring-slate-200">
          {(
            [
              ["Duty", result.duty_rate],
              ["Excise", result.excise_rate],
              ["VAT", result.vat_rate],
              ["Surtax", result.surtax_rate],
              ["Withholding", result.withholding_rate],
            ] as const
          ).map(([label, rate]) => (
            <Fragment key={label}>
              <dt className="text-slate-500">{label}</dt>
              <dd className="text-right font-medium tabular-nums text-slate-900">{rate}%</dd>
            </Fragment>
          ))}
        </dl>
        <div>
          <p className="font-medium text-slate-500">How the agent worked</p>
          <ol className="mt-1 space-y-0.5">
            {result.steps.map((step, index) => (
              <li key={index} className="truncate">
                {index + 1}. {step.tool.replace(/_/g, " ")}{" "}
                <span className="text-slate-400">
                  {Object.values(step.input)
                    .filter((value) => typeof value === "string")
                    .join(", ")
                    .slice(0, 40)}
                </span>
              </li>
            ))}
          </ol>
          <p className="mt-1 text-slate-400">{result.model}</p>
        </div>
      </div>
    </div>
  );
}

interface Props {
  data: InvoiceData;
  filename: string;
  shipmentId: string;
  documentId: string;
  classifications: Record<number, LineClassification>;
  state: StepState;
  classifying: boolean;
  elapsed: number;
  error: string | null;
  onClassify: () => void;
  onCodesChanged: () => void;
  /** Goods typed in by the user rather than read from a file. */
  typedIn: boolean;
  /** False in the public demo for typed-in goods: the AI must not see the visitor's data. */
  aiAllowed: boolean;
  /** The country the goods are imported into (Ethiopia unless chosen). */
  destination?: string;
}

export default function LineItemsCard(props: Props) {
  const { data, shipmentId, documentId, classifications, classifying } = props;
  const [open, setOpen] = useState<number | null>(null);
  const count = data.line_items.length;
  const coded = data.line_items.filter((_, i) => classifications[i]?.review || classifications[i]?.result).length;
  const fromInvoice = data.line_items.filter((_, i) => isFromInvoice(classifications[i]?.review?.note)).length;
  const toCheck = data.line_items.filter((_, i) => classifications[i]?.review?.note === PRINTED_OTHER_NOTE).length;
  const reviewed = data.line_items.filter((_, i) => classifications[i]?.review).length - fromInvoice;
  const hasSuggestions = Object.values(classifications).some((line) => line.result);

  const description = classifying
    ? `The agent is reading the tariff for ${count} item${count === 1 ? "" : "s"}… ${props.elapsed}s`
    : props.typedIn
      ? coded < count
        ? `${coded} of ${count} items have a code. Pick the rest with the pencil: search by product name or code.`
        : `All ${count} items have a code. Change any with the pencil.`
      : fromInvoice > 0 && !hasSuggestions
        ? coded < count
          ? `${fromInvoice} of ${count} HS codes taken from the invoice. Pick the other ${count - coded} with the pencil: their printed code fits more than one Ethiopian line.`
          : toCheck > 0
            ? `All ${count} HS codes taken from the invoice. ${toCheck} printed code${toCheck === 1 ? " fits" : "s fit"} more than one Ethiopian line, so the "Other" line was used: check the lines marked "check".`
            : `All ${count} HS codes taken from the invoice. Check them, or ask the AI for a second opinion.`
        : coded === 0
        ? `${count} line item${count === 1 ? "" : "s"} read from ${props.filename}. Next: suggest HS codes.`
        : `${coded} of ${count} coded · ${reviewed} reviewed. Confirm each code or correct it.`;

  return (
    <Card>
      <StepHeader
        number={1}
        state={props.state}
        title={props.typedIn ? "Your goods and HS codes" : "Line items and HS codes"}
        description={
          props.destination && props.destination !== "Ethiopia"
            ? `${description} For ${props.destination}, the first 6 digits apply; the last 2 are Ethiopia's own tariff lines.`
            : description
        }
        actions={
          props.aiAllowed && (
          <Button
            variant={hasSuggestions ? "secondary" : "primary"}
            loading={classifying}
            icon={<Icon.Sparkles className="h-4 w-4" />}
            onClick={props.onClassify}
            disabled={count === 0}
          >
            {classifying ? "Classifying…" : hasSuggestions ? "Suggest again" : "Suggest HS codes"}
          </Button>
          )
        }
      />

      <dl className="grid grid-cols-2 gap-4 border-b border-slate-100 px-5 py-4 sm:grid-cols-4 sm:px-6">
        {!props.typedIn && (
          <>
            <Field label="Seller" value={[data.seller.name, data.seller.country].filter(Boolean).join(", ")} />
            <Field label="Invoice" value={[data.invoice_number, data.invoice_date].filter(Boolean).join(" · ")} />
          </>
        )}
        <Field label="Origin · Incoterm" value={[data.country_of_origin, data.incoterm].filter(Boolean).join(" · ")} />
        <Field
          label="Invoice total"
          value={data.invoice_total !== null ? `${amount(data.invoice_total)} ${data.currency ?? ""}` : null}
        />
      </dl>

      {props.error && (
        <div className="px-5 pt-4 sm:px-6">
          <ErrorNote>{props.error}</ErrorNote>
        </div>
      )}

      <ul className="divide-y divide-slate-100 sm:hidden">
        {data.line_items.map((item, index) => {
          const line = classifications[index];
          return (
            <li key={index} className="px-5 py-4">
              <div className="flex gap-3">
                <span className="text-sm text-slate-400">{index + 1}</span>
                <div className="min-w-0 flex-1">
                  <p className="text-sm text-slate-900">
                    {item.description}
                    {line?.result && !line.review && line.result.questions.length > 0 && (
                      <span className="ml-2 align-middle">
                        <Badge tone="amber">question</Badge>
                      </span>
                    )}
                  </p>
                  <p className="mt-1 text-xs tabular-nums text-slate-500">
                    {item.quantity !== null ? `${amount(item.quantity)} ${item.unit ?? ""}`.trim() : "—"} ·{" "}
                    {amount(item.total_price)} {data.currency}
                  </p>
                  <div className="mt-2">
                    {classifying && !line ? (
                      <span className="inline-block h-5 w-28 animate-pulse rounded bg-slate-100" />
                    ) : (
                      <HsCodeCell
                        shipmentId={shipmentId}
                        documentId={documentId}
                        index={index}
                        line={line}
                        printedCode={item.hs_code_on_document}
                        open={open === index}
                        onToggle={() => setOpen(open === index ? null : index)}
                        onChanged={props.onCodesChanged}
                      />
                    )}
                  </div>
                  {open === index && line?.result && (
                    <div className="mt-3">
                      <Reasoning result={line.result} />
                    </div>
                  )}
                </div>
              </div>
            </li>
          );
        })}
      </ul>

      <div className="hidden overflow-x-auto sm:block">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs font-medium text-slate-500">
              <th className="py-2.5 pl-5 pr-2 sm:pl-6">#</th>
              <th className="px-2 py-2.5">Description</th>
              <th className="px-2 py-2.5 text-right">Qty</th>
              <th className="px-2 py-2.5 text-right">Value ({data.currency})</th>
              <th className="w-72 py-2.5 pl-4 pr-5 sm:pr-6">HS code</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {data.line_items.map((item, index) => {
              const line = classifications[index];
              return (
                <Fragment key={index}>
                  <tr className="align-top">
                    <td className="py-3 pl-5 pr-2 text-slate-400 sm:pl-6">{index + 1}</td>
                    <td className="px-2 py-3 text-slate-900">
                      {item.description}
                      {line?.result && !line.review && line.result.questions.length > 0 && (
                        <span className="ml-2 align-middle">
                          <Badge tone="amber">question</Badge>
                        </span>
                      )}
                    </td>
                    <td className="whitespace-nowrap px-2 py-3 text-right tabular-nums text-slate-600">
                      {item.quantity !== null ? `${amount(item.quantity)} ${item.unit ?? ""}`.trim() : "—"}
                    </td>
                    <td className="whitespace-nowrap px-2 py-3 text-right tabular-nums text-slate-900">
                      {amount(item.total_price)}
                    </td>
                    <td className="py-2.5 pl-4 pr-5 sm:pr-6">
                      {classifying && !line ? (
                        <span className="inline-block h-5 w-28 animate-pulse rounded bg-slate-100" />
                      ) : (
                        <HsCodeCell
                          shipmentId={shipmentId}
                          documentId={documentId}
                          index={index}
                          line={line}
                          printedCode={item.hs_code_on_document}
                          open={open === index}
                          onToggle={() => setOpen(open === index ? null : index)}
                          onChanged={props.onCodesChanged}
                        />
                      )}
                    </td>
                  </tr>
                  {open === index && line?.result && (
                    <tr>
                      <td colSpan={5} className="px-5 pb-4 sm:px-6">
                        <Reasoning result={line.result} />
                      </td>
                    </tr>
                  )}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>

      {data.warnings.length > 0 && (
        <div className="border-t border-slate-100 px-5 py-4 sm:px-6">
          <p className="flex items-center gap-1.5 text-xs font-medium text-amber-800">
            <Icon.Alert className="h-4 w-4" /> Found while reading the invoice
          </p>
          <ul className="mt-1.5 space-y-1 text-sm text-slate-700">
            {data.warnings.map((warning, index) => (
              <li key={index}>{warning}</li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}
