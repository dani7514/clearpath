"use client";

import { useEffect, useState } from "react";

import ChecklistCard from "@/components/ChecklistCard";
import { NEW_SHIPMENT_EVENT } from "@/components/Header";
import LineItemsCard from "@/components/LineItemsCard";
import ProcessCard from "@/components/ProcessCard";
import SummaryPanel from "@/components/SummaryPanel";
import TaxesCard, { type CostInputs } from "@/components/TaxesCard";
import UploadStep from "@/components/UploadStep";
import WorldDutyCard from "@/components/WorldDutyCard";
import { money, type StepState } from "@/components/ui";
import { refreshAccount } from "@/lib/account";
import {
  classifyDocument,
  cleanAmount,
  ETHIOPIA,
  setDestination,
  worldEstimateDocument,
  createManualInvoice,
  createShipment,
  downloadReport,
  estimateDocument,
  extractDocument,
  getChecklist,
  getClassifications,
  getCountries,
  getExtraction,
  getShipment,
  getHealth,
  getProcess,
  fromInvoice,
  uploadDocument,
  type Checklist,
  type Country,
  type Estimate,
  type WorldEstimate,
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
  /** The country the goods are imported into. */
  destination: Country;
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
    internalFreight: "",
    otherCosts: "",
    deductions: "",
    // Insurance is typed in birr. Left empty, the estimate uses any amount printed on the invoice, converted.
    insurance: insuranceEtb,
    incoterm: data.incoterm ?? "",
  };
}

function toOptions(inputs: CostInputs) {
  return {
    freight: cleanAmount(inputs.freight) ?? "0",
    internal_freight: cleanAmount(inputs.internalFreight),
    other_costs: cleanAmount(inputs.otherCosts),
    deductions: cleanAmount(inputs.deductions),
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
  // "New shipment" in the menu: start again, even when this page is already open.
  useEffect(() => {
    const onNew = () => {
      handleReset();
      window.scrollTo({ top: 0 });
    };
    window.addEventListener(NEW_SHIPMENT_EVENT, onNew);
    return () => window.removeEventListener(NEW_SHIPMENT_EVENT, onNew);
  });
  const [uploadBusy, setUploadBusy] = useState<string | null>(null);

  // /shipment?id=…: reopen a saved shipment (from My shipments).
  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("id");
    if (!id) return;
    let cancelled = false;
    (async () => {
      setUploadBusy("Opening the shipment…");
      try {
        const shipment = await getShipment(id);
        const document =
          shipment.documents.find((d) => d.kind === "invoice" || d.kind === "manual") ?? shipment.documents[0];
        if (!document) throw new Error("This shipment has no invoice yet.");
        const [extraction, countries] = await Promise.all([getExtraction(id, document.id), getCountries()]);
        const destination = countries.find((c) => c.code === shipment.destination) ?? countries[0];
        if (!cancelled) {
          await open({ shipmentId: id, reference: shipment.reference, document, data: extraction.data, destination });
        }
      } catch (err) {
        if (!cancelled) setUploadError(message(err, "Could not open the shipment."));
      } finally {
        if (!cancelled) setUploadBusy(null);
      }
    })();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, on arrival
  }, []);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const [lines, setLines] = useState<Lines>({});
  const [classifying, setClassifying] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [classifyError, setClassifyError] = useState<string | null>(null);

  const [inputs, setInputs] = useState<CostInputs>({ freight: "", internalFreight: "", otherCosts: "", deductions: "", insurance: "", incoterm: "" });
  const [estimate, setEstimate] = useState<Estimate | null>(null);
  const [world, setWorld] = useState<WorldEstimate | null>(null);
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

    const ethiopia = current.destination.code === ETHIOPIA;
    if (coded === current.data.line_items.length && coded > 0 && (ethiopia || current.destination.duty_data)) {
      setEstimating(true);
      try {
        if (ethiopia) {
          setEstimate(await estimateDocument(shipmentId, document.id, toOptions(currentInputs)));
          setWorld(null);
        } else {
          setWorld(await worldEstimateDocument(shipmentId, document.id, toOptions(currentInputs)));
          setEstimate(null);
          // the process shows the duty once the tariff is downloaded
          getProcess(shipmentId, document.id, toOptions(currentInputs)).then(setProcess).catch(() => undefined);
        }
        setEstimateError(null);
      } catch (err) {
        setEstimate(null);
        setWorld(null);
        setEstimateError(message(err, "Estimate failed."));
      } finally {
        setEstimating(false);
      }
    } else {
      setEstimate(null);
      setWorld(null);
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
    setWorld(null);
    setEstimateError(null);
    setChecklist(null);
    setProcess(null);
    setLoaded(current);
    window.scrollTo({ top: 0 });
    const stored = await reloadLines(current);
    await refresh(current, stored, startInputs);
  }

  async function handleFile(file: File, reference: string, destination: Country) {
    setUploadError(null);
    try {
      setUploadBusy("Uploading…");
      const shipment = await createShipment(reference.trim() || undefined, destination.code);
      const document = await uploadDocument(shipment.id, file, "invoice");
      setUploadBusy("Reading the invoice…");
      const extraction = await extractDocument(shipment.id, document.id);
      await open({ shipmentId: shipment.id, reference: shipment.reference, document, data: extraction.data, destination });
      void refreshAccount(true); // a credit may have been used
    } catch (err) {
      setUploadError(message(err, "Upload failed."));
    } finally {
      setUploadBusy(null);
    }
  }

  async function handleManual(invoice: ManualInvoice, insuranceEtb: string, destination: Country) {
    setUploadError(null);
    try {
      setUploadBusy("Saving your goods…");
      const shipment = await createShipment(undefined, destination.code);
      const { document, extraction } = await createManualInvoice(shipment.id, invoice);
      const data = extraction.data;
      await open(
        { shipmentId: shipment.id, reference: shipment.reference, document, data, destination },
        destination.code === ETHIOPIA ? insuranceEtb : (data.insurance_cost?.toString() ?? ""),
      );
      void refreshAccount(true); // a credit may have been used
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

  async function handleDestination(destination: Country) {
    if (!loaded || destination.code === loaded.destination.code) return;
    try {
      await setDestination(loaded.shipmentId, destination.code);
    } catch (err) {
      setEstimateError(message(err, "Could not change the country."));
      return;
    }
    const next = { ...loaded, destination };
    // Insurance is in birr for Ethiopia and in the invoice currency elsewhere: start again from the invoice.
    const nextInputs = { ...inputs, insurance: destination.code === ETHIOPIA ? "" : (loaded.data.insurance_cost?.toString() ?? "") };
    setLoaded(next);
    setInputs(nextInputs);
    setEstimate(null);
    setWorld(null);
    setEstimateError(null);
    setChecklist(null);
    await refresh(next, lines, nextInputs);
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
    if (window.location.search) window.history.replaceState(null, "", window.location.pathname);
    setLoaded(null);
    setLines({});
    setEstimate(null);
    setWorld(null);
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
  const ethiopia = loaded.destination.code === ETHIOPIA;
  const step2: StepState = estimate || world ? "done" : allCoded ? "active" : "todo";
  const step3: StepState = checklist ? "done" : codedCount > 0 ? "active" : "todo";

  return (
    <div className="mx-auto grid w-full max-w-7xl gap-6 px-4 pb-28 pt-6 sm:px-6 sm:pt-8 lg:grid-cols-[minmax(0,1fr)_20rem] lg:pb-8">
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
          destination={loaded.destination.name}
          aiAllowed={!(demo && typedIn)}
          onCodesChanged={handleCodesChanged}
        />
        {ethiopia ? (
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
        ) : (
          <WorldDutyCard
            state={step2}
            country={loaded.destination.name}
            currency={data.currency ?? ""}
            inputs={inputs}
            onInputs={setInputs}
            estimate={world}
            busy={estimating}
            error={estimateError}
            blocked={
              !loaded.destination.duty_data
                ? `No duty data for ${loaded.destination.name}: ask its customs or a customs broker for the rates.`
                : allCoded
                  ? null
                  : `Needs an HS code on every line (${codedCount} of ${lineCount} so far).`
            }
            onRecalculate={handleRecalculate}
          />
        )}
        <ChecklistCard
          state={step3}
          data={data}
          checklist={checklist}
          ethiopia={ethiopia}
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
      <MobileTotal
        label={ethiopia ? "Total at customs" : `Duty and VAT in ${loaded.destination.name}`}
        amount={ethiopia ? estimate?.total_payable : world?.total}
        currency={ethiopia ? "ETB" : (world?.currency ?? data.currency ?? "")}
        pending={codedCount < lineCount ? `${codedCount} of ${lineCount} lines coded` : estimating ? "Calculating…" : "Not calculated yet"}
      />
      <aside id="summary" className="scroll-mt-20">
        <SummaryPanel
          filename={loaded.document.filename}
          reference={loaded.reference}
          typedIn={typedIn}
          lineCount={lineCount}
          codedCount={codedCount}
          reviewedCount={reviewedCount}
          printedCount={printedCount}
          estimate={estimate}
          world={world}
          destination={loaded.destination}
          onDestination={handleDestination}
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

/** On phones the summary sits at the bottom of the page: keep the total in view, with a jump to the summary. */
function MobileTotal({ label, amount, currency, pending }: {
  label: string;
  amount: string | undefined;
  currency: string;
  pending: string;
}) {
  return (
    <div className="fixed inset-x-0 bottom-0 z-20 border-t border-slate-200 bg-white/95 px-4 pb-[calc(0.75rem+env(safe-area-inset-bottom))] pt-3 shadow-[0_-4px_12px_rgba(15,23,42,0.06)] backdrop-blur lg:hidden">
      <div className="mx-auto flex max-w-3xl items-center justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-xs text-slate-500">{label}</p>
          {amount ? (
            <p className="text-lg font-semibold tabular-nums text-emerald-800">
              {money(amount, 0)} <span className="text-sm font-medium text-slate-500">{currency}</span>
            </p>
          ) : (
            <p className="text-sm text-slate-600">{pending}</p>
          )}
        </div>
        <a
          href="#summary"
          className="shrink-0 rounded-lg bg-slate-900 px-3.5 py-2 text-sm font-medium text-white hover:bg-slate-800"
        >
          Summary & report
        </a>
      </div>
    </div>
  );
}
