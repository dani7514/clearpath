"use client";

import { Badge, Card, cx, ErrorNote, Icon, StepHeader, type StepState } from "@/components/ui";
import type { Checklist, ChecklistRequirement, InvoiceData } from "@/lib/api";

const KIND = {
  prohibited: { label: "Prohibited", tone: "red", icon: Icon.Ban, ring: "ring-red-200 bg-red-50/60" },
  permit: { label: "Permit", tone: "blue", icon: Icon.Shield, ring: "ring-slate-200 bg-white" },
  conformity: { label: "Check", tone: "amber", icon: Icon.Info, ring: "ring-slate-200 bg-white" },
  note: { label: "Note", tone: "neutral", icon: Icon.Info, ring: "ring-slate-200 bg-white" },
  document: { label: "Document", tone: "neutral", icon: Icon.Doc, ring: "ring-slate-200 bg-white" },
} as const;

function Requirement({ item, data }: { item: ChecklistRequirement; data: InvoiceData }) {
  const kind = KIND[item.kind];
  const KindIcon = kind.icon;
  const forms = item.forms.filter((form) => form.documents.length > 0);
  return (
    <li className={cx("rounded-xl p-4 ring-1 ring-inset", kind.ring)}>
      <div className="flex items-start gap-3">
        <KindIcon className={cx("mt-0.5 h-5 w-5 shrink-0", item.kind === "prohibited" ? "text-red-600" : "text-slate-400")} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="font-medium text-slate-900">{item.title}</span>
            <Badge tone={kind.tone}>{kind.label}</Badge>
            {item.confidence !== "high" && (
              <span className="text-xs text-slate-400" title="How sure this rule is">{item.confidence} confidence</span>
            )}
          </div>
          <p className="text-sm text-slate-500">{item.agency}</p>
          {item.lines.length > 0 && (
            <p className="mt-1.5 flex flex-wrap gap-1">
              {item.lines.map((index) => (
                <span key={index} className="rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-600">
                  {index + 1}. {data.line_items[index]?.description.slice(0, 40)}
                </span>
              ))}
            </p>
          )}
          <ul className="mt-2 space-y-1 text-sm text-slate-700">
            {item.requirements.map((requirement, index) => (
              <li key={index} className="flex gap-2">
                <span className="mt-2 h-1 w-1 shrink-0 rounded-full bg-slate-400" />
                {requirement}
              </li>
            ))}
          </ul>
          {item.note && <p className="mt-2 text-xs text-slate-500">{item.note}</p>}
          {(forms.length > 0 || item.sources.length > 0) && (
            <details className="mt-3 text-xs">
              <summary className="cursor-pointer font-medium text-slate-500 hover:text-slate-800">
                Single Window forms and sources
              </summary>
              <div className="mt-2 grid gap-3 sm:grid-cols-2">
                {forms.map((form) => (
                  <div key={form.form_code} className="rounded-lg bg-slate-50 p-3">
                    <p className="font-medium text-slate-700">{form.form_name}</p>
                    <ul className="mt-1 space-y-0.5 text-slate-600">
                      {form.documents.map((document) => (
                        <li key={document.name} className="flex items-center gap-1.5">
                          {document.required ? (
                            <Icon.Check className="h-3.5 w-3.5 text-emerald-600" />
                          ) : (
                            <span className="h-3.5 w-3.5 rounded-sm ring-1 ring-inset ring-slate-300" />
                          )}
                          {document.name}
                          {!document.required && <span className="text-slate-400">if applicable</span>}
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
                <ul className="space-y-1">
                  {item.sources.map((source) => (
                    <li key={source.url}>
                      <a href={source.url} target="_blank" rel="noreferrer" className="inline-flex items-start gap-1 text-sky-700 hover:underline">
                        <Icon.External className="mt-0.5 h-3 w-3 shrink-0" />
                        {source.title}
                      </a>
                    </li>
                  ))}
                </ul>
              </div>
            </details>
          )}
        </div>
      </div>
    </li>
  );
}

interface Props {
  state: StepState;
  data: InvoiceData;
  checklist: Checklist | null;
  error: string | null;
  blocked: string | null;
  /** False for other countries: only the general list, no goods rules. */
  ethiopia?: boolean;
}

export default function ChecklistCard({ state, data, checklist, error, blocked, ethiopia = true }: Props) {
  return (
    <Card>
      <StepHeader
        number={3}
        state={state}
        title="Documents and permits"
        description={
          blocked ??
          (ethiopia
            ? "What the agencies and your bank will ask for, based on the HS codes."
            : "The documents customs usually asks for. Local permits are known for Ethiopia only.")
        }
      />
      {(error || (checklist && !blocked)) && (
      <div className="space-y-6 px-5 py-5 sm:px-6">
        {error && <ErrorNote>{error}</ErrorNote>}
        {checklist && !blocked && (
          <>
            {ethiopia && (
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">For these goods</h3>
              {checklist.goods.length === 0 ? (
                <p className="mt-2 flex items-center gap-2 text-sm text-slate-600">
                  <Icon.Check className="h-4 w-4 text-emerald-600" />
                  No agency permits found for these HS codes.
                </p>
              ) : (
                <ul className="mt-3 space-y-3">
                  {checklist.goods.map((item) => (
                    <Requirement key={item.id} item={item} data={data} />
                  ))}
                </ul>
              )}
              {checklist.unclassified_lines.length > 0 && (
                <p className="mt-3 text-sm text-amber-800">
                  Not checked yet (no HS code): line {checklist.unclassified_lines.map((i) => i + 1).join(", ")}
                </p>
              )}
            </div>
            )}
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">For every import</h3>
              <ul className="mt-3 space-y-3">
                {checklist.general.map((item) => (
                  <Requirement key={item.id} item={item} data={data} />
                ))}
              </ul>
            </div>
            <p className="text-xs text-slate-500">{checklist.disclaimer}</p>
          </>
        )}
      </div>
      )}
    </Card>
  );
}
