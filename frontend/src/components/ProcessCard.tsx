"use client";

import Link from "next/link";
import { useState } from "react";

import { Badge, Button, Card, cx, ErrorNote, Icon, StepHeader, type StepState } from "@/components/ui";
import {
  markStageDone,
  setProcessMode,
  undoStage,
  type EstimateOptions,
  type ProcessStage,
  type ShippingProcess,
  type TransportMode,
} from "@/lib/api";

const MODE_ICON = { sea: Icon.Ship, air: Icon.Plane, road: Icon.Truck } as const;
const MODE_SHORT: Record<TransportMode, string> = { sea: "Sea", air: "Air", road: "Road" };

/** Today in the user's time zone, as YYYY-MM-DD. */
function today(): string {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
}

function formatDate(value: string): string {
  return new Date(`${value}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

interface StageProps {
  stage: ProcessStage;
  last: boolean;
  open: boolean;
  busy: boolean;
  onToggle: () => void;
  onDone: (doneOn: string, note: string) => void;
  onUndo: () => void;
}

function StageItem({ stage, last, open, busy, onToggle, onDone, onUndo }: StageProps) {
  const [doneOn, setDoneOn] = useState(today);
  const [note, setNote] = useState("");
  const done = stage.status === "done";
  const current = stage.status === "current";

  return (
    <li className="relative flex gap-4">
      {/* rail */}
      <div className="flex flex-col items-center">
        <span
          className={cx(
            "z-10 mt-1 flex h-6 w-6 shrink-0 items-center justify-center rounded-full",
            done && "bg-emerald-600 text-white",
            current && "bg-white ring-2 ring-slate-900",
            stage.status === "todo" && "bg-white ring-1 ring-slate-300",
          )}
        >
          {done && <Icon.Check className="h-3.5 w-3.5" />}
          {current && <span className="h-2 w-2 rounded-full bg-slate-900" />}
        </span>
        {!last && <span className={cx("-mb-1 w-px flex-1", done ? "bg-emerald-300" : "bg-slate-200")} />}
      </div>

      <div className={cx("min-w-0 flex-1 pb-5", last && "pb-0")}>
        <button type="button" onClick={onToggle} className="group flex w-full items-start justify-between gap-3 text-left">
          <span className="min-w-0">
            <span className="flex flex-wrap items-center gap-2">
              <span className={cx("font-medium", stage.status === "todo" ? "text-slate-700" : "text-slate-900")}>
                {stage.title}
              </span>
              {current && <Badge tone="blue">Next</Badge>}
              {stage.warning && <Badge tone="red">Blocked</Badge>}
            </span>
            <span className="mt-0.5 block text-sm text-slate-500">
              {stage.who}
              {stage.typical && <span className="text-slate-400"> · {stage.typical}</span>}
            </span>
            {done && (
              <span className="mt-0.5 block text-xs text-emerald-700">
                Done {stage.done_on ? formatDate(stage.done_on) : ""}
                {stage.note && <span className="text-slate-500"> · {stage.note}</span>}
              </span>
            )}
          </span>
          <Icon.Chevron
            className={cx("mt-1 h-4 w-4 shrink-0 text-slate-400 transition group-hover:text-slate-700", open && "rotate-180")}
          />
        </button>

        {open && (
          <div className="mt-3 space-y-3 rounded-xl bg-slate-50 p-4 text-sm">
            {stage.warning && (
              <p className="flex items-start gap-2 text-red-700">
                <Icon.Ban className="mt-0.5 h-4 w-4 shrink-0" />
                {stage.warning}
              </p>
            )}
            <p className="text-slate-700">{stage.summary}</p>
            <ul className="space-y-1 text-slate-700">
              {stage.actions.map((action) => (
                <li key={action} className="flex gap-2">
                  <span className="mt-2 h-1 w-1 shrink-0 rounded-full bg-slate-400" />
                  {action}
                </li>
              ))}
            </ul>
            {stage.documents.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-xs font-medium text-slate-500">Documents</span>
                {stage.documents.map((document) => (
                  <span key={document} className="inline-flex items-center gap-1 rounded-md bg-white px-2 py-0.5 text-xs text-slate-700 ring-1 ring-inset ring-slate-200">
                    <Icon.Doc className="h-3 w-3 text-slate-400" />
                    {document}
                  </span>
                ))}
              </div>
            )}

            <div className="border-t border-slate-200 pt-3">
              {done ? (
                <Button size="sm" variant="secondary" loading={busy} icon={<Icon.Undo className="h-3.5 w-3.5" />} onClick={onUndo}>
                  Mark as not done
                </Button>
              ) : (
                <form
                  className="flex flex-wrap items-end gap-2"
                  onSubmit={(event) => {
                    event.preventDefault();
                    onDone(doneOn, note);
                  }}
                >
                  <label className="text-xs text-slate-500">
                    Done on
                    <input
                      type="date"
                      value={doneOn}
                      max={today()}
                      onChange={(e) => setDoneOn(e.target.value)}
                      className="mt-1 block rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 focus:border-emerald-600 focus:outline-none"
                    />
                  </label>
                  <label className="min-w-40 flex-1 text-xs text-slate-500">
                    Note
                    <input
                      value={note}
                      maxLength={500}
                      onChange={(e) => setNote(e.target.value)}
                      placeholder="optional, e.g. LC no. or container no."
                      className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 focus:border-emerald-600 focus:outline-none"
                    />
                  </label>
                  <Button type="submit" size="sm" loading={busy} icon={<Icon.Check className="h-3.5 w-3.5" />}>
                    Mark done
                  </Button>
                </form>
              )}
            </div>
          </div>
        )}
      </div>
    </li>
  );
}

interface Props {
  shipmentId: string;
  documentId: string;
  options: EstimateOptions;
  process: ShippingProcess | null;
  error: string | null;
  onChange: (process: ShippingProcess) => void;
}

export default function ProcessCard({ shipmentId, documentId, options, process, error, onChange }: Props) {
  const [opened, setOpened] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  async function run(key: string, action: () => Promise<ShippingProcess>, followCurrent = false) {
    setBusy(key);
    setActionError(null);
    try {
      onChange(await action());
      if (followCurrent) setOpened(null);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Could not save.");
    } finally {
      setBusy(null);
    }
  }

  const state: StepState = !process ? "todo" : process.done === process.total ? "done" : "active";
  const open = opened ?? process?.current ?? null;
  const next = process?.stages.find((stage) => stage.status === "current");

  const modeSwitch = process && (
    <div className="inline-flex rounded-lg bg-slate-100 p-0.5" role="radiogroup" aria-label="Transport mode">
      {(Object.keys(process.modes) as TransportMode[]).map((mode) => {
        const ModeIcon = MODE_ICON[mode];
        const active = process.mode === mode;
        return (
          <button
            key={mode}
            type="button"
            role="radio"
            aria-checked={active}
            title={process.modes[mode]}
            disabled={busy !== null}
            onClick={() => !active && run(`mode-${mode}`, () => setProcessMode(shipmentId, documentId, mode, options))}
            className={cx(
              "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-sm transition",
              active ? "bg-white font-medium text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-800",
            )}
          >
            <ModeIcon className="h-4 w-4" />
            {MODE_SHORT[mode]}
          </button>
        );
      })}
    </div>
  );

  // Group the stages by phase, keeping their order.
  const phases: { phase: string; stages: ProcessStage[] }[] = [];
  for (const stage of process?.stages ?? []) {
    const last = phases[phases.length - 1];
    if (last && last.phase === stage.phase) last.stages.push(stage);
    else phases.push({ phase: stage.phase, stages: [stage] });
  }

  return (
    <Card>
      <StepHeader
        number={4}
        state={state}
        title="Shipping process"
        description={
          process
            ? `${process.mode_label}: ${process.done} of ${process.total} stages done${next ? `. Next: ${next.title.toLowerCase()}.` : "."}`
            : "From the deal with your supplier to collecting the goods."
        }
        actions={modeSwitch}
      />
      {(error || actionError) && (
        <div className="px-5 pt-4 sm:px-6">
          <ErrorNote>{error ?? actionError}</ErrorNote>
        </div>
      )}
      {process && (
        <div className="px-5 py-5 sm:px-6">
          <p className="mb-5 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-slate-600">
            <Icon.Info className="h-4 w-4 shrink-0 text-slate-400" />
            Have an air waybill or container number?
            <Link href="/track" className="font-medium text-emerald-700 hover:underline">
              Track the shipment
            </Link>
          </p>
          <div className="mb-6 h-1.5 overflow-hidden rounded-full bg-slate-100">
            <div
              className="h-full rounded-full bg-emerald-600 transition-all"
              style={{ width: `${(process.done / process.total) * 100}%` }}
            />
          </div>
          {process.blockers.length > 0 && (
            <p className="mb-5 flex items-start gap-2 rounded-xl bg-red-50 px-4 py-3 text-sm text-red-800 ring-1 ring-inset ring-red-200">
              <Icon.Ban className="mt-0.5 h-4 w-4 shrink-0" />
              <span>
                <span className="font-medium">This shipment cannot go ahead as invoiced:</span>{" "}
                {process.blockers.join("; ")}. Remove these goods or check with the agency first.
              </span>
            </p>
          )}
          <div className="space-y-6">
            {phases.map(({ phase, stages }) => (
              <section key={phase}>
                <h3 className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-500">{phase}</h3>
                <ol>
                  {stages.map((stage, index) => (
                    <StageItem
                      key={`${process.mode}-${stage.id}`}
                      stage={stage}
                      last={index === stages.length - 1}
                      open={open === stage.id}
                      busy={busy === stage.id}
                      onToggle={() => setOpened(open === stage.id ? "" : stage.id)}
                      onDone={(doneOn, note) =>
                        run(stage.id, () => markStageDone(shipmentId, documentId, stage.id, doneOn, note, options), true)
                      }
                      onUndo={() => run(stage.id, () => undoStage(shipmentId, documentId, stage.id, options))}
                    />
                  ))}
                </ol>
              </section>
            ))}
          </div>
          <details className="mt-6 text-xs">
            <summary className="cursor-pointer font-medium text-slate-500 hover:text-slate-800">Sources</summary>
            <ul className="mt-2 space-y-1">
              {process.sources.map((source) => (
                <li key={source.url}>
                  <a href={source.url} target="_blank" rel="noreferrer" className="inline-flex items-start gap-1 text-sky-700 hover:underline">
                    <Icon.External className="mt-0.5 h-3 w-3 shrink-0" />
                    {source.title}
                  </a>
                </li>
              ))}
            </ul>
          </details>
          <p className="mt-3 text-xs text-slate-500">{process.disclaimer}</p>
        </div>
      )}
    </Card>
  );
}
