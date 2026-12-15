"use client";

import { useEffect, useState } from "react";

import ChecklistCard from "@/components/ChecklistCard";
import LineItemsCard from "@/components/LineItemsCard";
import ProcessCard from "@/components/ProcessCard";
import SummaryPanel from "@/components/SummaryPanel";
import TaxesCard, { type CostInputs } from "@/components/TaxesCard";
import UploadStep from "@/components/UploadStep";
import type { StepState } from "@/components/ui";
import {
  classifyDocument,
  cleanAmount,
  createManualInvoice,
  createShipment,
  downloadReport,
  estimateDocument,
  extractDocument,
  getChecklist,
  getClassifications,
  getHealth,
  getProcess,
  fromInvoice,
  uploadDocument,
  type Checklist,
  type Estimate,
  type InvoiceData,
  type LineClassification,
  type ManualInvoice,
  type ShippingProcess,
  type UploadedDocument,
} from "@/lib/api";

type Lines = Record<number, LineClassification>;

interface Loaded {
  shipmentId: string;
  reference: string | null;
  document: UploadedDocument;
  data: InvoiceData;
}

function message(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message : fallback;
}

function codeOf(line: LineClassification | undefined): string | null {
  return line?.review?.hs_code ?? line?.result?.hs_code ?? null;
}

function toInputs(data: InvoiceData, insuranceEtb = ""): CostInputs {
  return {
    freight: data.freight_cost?.toString() ?? "",
    // Insurance is typed in birr. Left empty, the estimate uses any amount printed on the invoice, converted.
    insurance: insuranceEtb,
    incoterm: data.incoterm ?? "",
  };
}

function toOptions(inputs: CostInputs) {
  return {
    freight: cleanAmount(inputs.freight) ?? "0",
    insurance: cleanAmount(inputs.insurance),
    incoterm: inputs.incoterm.trim() || undefined,
  };
}

export default function Workspace() {
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [demo, setDemo] = useState(false);

  useEffect(() => {
    let cancelled = false;
    getHealth()
      .then((health) => !cancelled && setDemo(health.demo_mode))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);
  const [uploadBusy, setUploadBusy] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const [lines, setLines] = useState<Lines>({});
  const [classifying, setClassifying] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [classifyError, setClassifyError] = useState<string | null>(null);

  const [inputs, setInputs] = useState<CostInputs>({ freight: "", insurance: "", incoterm: "" });
  const [estimate, setEstimate] = useState<Estimate | null>(null);
  const [estimating, setEstimating] = useState(false);
  const [estimateError, setEstimateError] = useState<string | null>(null);

  const [checklist, setChecklist] = useState<Checklist | null>(null);
  const [checklistError, setChecklistError] = useState<string | null>(null);

  const [process, setProcess] = useState<ShippingProcess | null>(null);
  const [processError, setProcessError] = useState<string | null>(null);

  const [reporting, setReporting] = useState(false);
  const [reportError, setReportError] = useState<string | null>(null);

  useEffect(() => {
    if (!classifying) return;
    const started = Date.now();
    const timer = setInterval(() => setElapsed(Math.round((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
  }, [classifying]);

  const lineCount = loaded?.data.line_items.length ?? 0;
  const indexes = Array.from({ length: lineCount }, (_, i) => i);
  const codedCount = indexes.filter((i) => codeOf(lines[i])).length;
  const reviewedCount = indexes.filter((i) => lines[i]?.review).length;
  const printedCount = indexes.filter((i) => fromInvoice(lines[i]?.review?.note)).length;
  const allCoded = lineCount > 0 && codedCount === lineCount;

  /** Recompute the estimate and checklist after codes or values change. */
  async function refresh(current: Loaded, currentLines: Lines, currentInputs: CostInputs) {
    const coded = current.data.line_items.filter((_, i) => codeOf(currentLines[i])).length;
    const { shipmentId, document } = current;

    getProcess(shipmentId, document.id, toOptions(currentInputs))
      .then((result) => {
        setProcess(result);
        setProcessError(null);
      })
      .catch((err) => setProcessError(message(err, "Could not load the shipping process.")));

    if (coded > 0) {
      getChecklist(shipmentId, document.id)
        .then((result) => {
          setChecklist(result);
          setChecklistError(null);
        })
        .catch((err) => setChecklistError(message(err, "Could not build the checklist.")));
    } else {
      setChecklist(null);
    }

    if (coded === current.data.line_items.length && coded > 0) {
      setEstimating(true);
      try {
        setEstimate(await estimateDocument(shipmentId, document.id, toOptions(currentInputs)));
        setEstimateError(null);
      } catch (err) {
        setEstimate(null);
        setEstimateError(message(err, "Estimate failed."));
      } finally {
        setEstimating(false);
      }
    } else {
      setEstimate(null);
    }
  }

  async function reloadLines(current: Loaded, keepErrorsFrom: Lines = {}): Promise<Lines> {
    const stored = await getClassifications(current.shipmentId, current.document.id);
    const next: Lines = Object.fromEntries(stored.map((line) => [line.item_index, line]));
    for (const [index, line] of Object.entries(keepErrorsFrom)) {
      const i = Number(index);
      if (line.error && !next[i]) next[i] = { ...line, review: null };
    }
    setLines(next);
    return next;
  }

  /** Show a freshly read or typed-in invoice and work out what can be worked out. */
  async function open(current: Loaded, insuranceEtb = "") {
    const startInputs = toInputs(current.data, insuranceEtb);
    setInputs(startInputs);
    setLines({});
    setEstimate(null);
    setChecklist(null);
    setProcess(null);
    setLoaded(current);
    window.scrollTo({ top: 0 });
    const stored = await reloadLines(current);
    await refresh(current, stored, startInputs);
  }

  async function handleFile(file: File, reference: string) {
    setUploadError(null);
    try {
      setUploadBusy("Uploading…");
      const shipment = await createShipment(reference.trim() || undefined);
      const document = await uploadDocument(shipment.id, file, "invoice");
      setUploadBusy("Reading the invoice…");
      const extraction = await extractDocument(shipment.id, document.id);
      await open({ shipmentId: shipment.id, reference: shipment.reference, document, data: extraction.data });
    } catch (err) {
      setUploadError(message(err, "Upload failed."));
    } finally {
      setUploadBusy(null);
    }
  }

  async function handleManual(invoice: ManualInvoice, insuranceEtb: string) {
    setUploadError(null);
    try {
      setUploadBusy("Saving your goods…");
      const shipment = await createShipment();
      const { document, extraction } = await createManualInvoice(shipment.id, invoice);
      await open({ shipmentId: shipment.id, reference: shipment.reference, document, data: extraction.data }, insuranceEtb);
    } catch (err) {
      setUploadError(message(err, "Could not save the goods."));
    } finally {
      setUploadBusy(null);
    }
  }

  async function handleClassify() {
    if (!loaded) return;
    setElapsed(0);
    setClassifying(true);
    setClassifyError(null);
    try {
      const results = await classifyDocument(loaded.shipmentId, loaded.document.id);
      const failed: Lines = Object.fromEntries(results.filter((r) => r.error).map((r) => [r.item_index, r]));
      const next = await reloadLines(loaded, failed);
      await refresh(loaded, next, inputs);
    } catch (err) {
      setClassifyError(message(err, "Classification failed."));
    } finally {
      setClassifying(false);
    }
  }

  async function handleCodesChanged() {
    if (!loaded) return;
    const next = await reloadLines(loaded, lines);
    await refresh(loaded, next, inputs);
  }

  async function handleRecalculate() {
    if (!loaded) return;
    await refresh(loaded, lines, inputs);
  }

  async function handleReport() {
    if (!loaded) return;
    setReporting(true);
    setReportError(null);
    try {
      await downloadReport(loaded.shipmentId, loaded.document.id, toOptions(inputs));
    } catch (err) {
      setReportError(message(err, "Report failed."));
    } finally {
      setReporting(false);
    }
  }

  function handleReset() {
    setLoaded(null);
    setLines({});
    setEstimate(null);
    setChecklist(null);
    setProcess(null);
    setProcessError(null);
    setEstimateError(null);
    setChecklistError(null);
    setClassifyError(null);
    setUploadError(null);
  }

  if (!loaded) {
    return (
      <div className="mx-auto w-full max-w-7xl px-4 py-12 sm:px-6 sm:py-16">
        <UploadStep busy={uploadBusy} error={uploadError} demo={demo} onFile={handleFile} onManual={handleManual} />
      </div>
    );
  }

  const { data } = loaded;
  const typedIn = loaded.document.kind === "manual";
  const step1: StepState = reviewedCount === lineCount ? "done" : "active";
  const step2: StepState = estimate ? "done" : allCoded ? "active" : "todo";
  const step3: StepState = checklist ? "done" : codedCount > 0 ? "active" : "todo";

  return (
    <div className="mx-auto grid w-full max-w-7xl gap-6 px-4 py-8 sm:px-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
      <div className="min-w-0 space-y-6">
        <LineItemsCard
          data={data}
          filename={loaded.document.filename}
          shipmentId={loaded.shipmentId}
          documentId={loaded.document.id}
          classifications={lines}
          state={step1}
          classifying={classifying}
          elapsed={elapsed}
          error={classifyError}
          onClassify={handleClassify}
          typedIn={typedIn}
          aiAllowed={!(demo && typedIn)}
          onCodesChanged={handleCodesChanged}
        />
        <TaxesCard
          state={step2}
          currency={data.currency ?? ""}
          inputs={inputs}
          onInputs={setInputs}
          estimate={estimate}
          busy={estimating}
          error={estimateError}
          blocked={allCoded ? null : `Needs an HS code on every line (${codedCount} of ${lineCount} so far).`}
          onRecalculate={handleRecalculate}
        />
        <ChecklistCard
          state={step3}
          data={data}
          checklist={checklist}
          error={checklistError}
          blocked={codedCount > 0 ? null : "Appears once lines have HS codes."}
        />
        <ProcessCard
          shipmentId={loaded.shipmentId}
          documentId={loaded.document.id}
          options={toOptions(inputs)}
          process={process}
          error={processError}
          onChange={setProcess}
        />
      </div>
      <aside>
        <SummaryPanel
          filename={loaded.document.filename}
          reference={loaded.reference}
          typedIn={typedIn}
          lineCount={lineCount}
          codedCount={codedCount}
          reviewedCount={reviewedCount}
          printedCount={printedCount}
          estimate={estimate}
          checklist={checklist}
          process={process}
          reporting={reporting}
          reportError={reportError}
          onReport={handleReport}
          onReset={handleReset}
        />
      </aside>
    </div>
  );
}
