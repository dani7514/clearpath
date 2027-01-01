import { withAuth } from "@/lib/session";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type DocumentKind = "invoice" | "packing_list" | "bill_of_lading" | "other";

export interface TariffLine {
  hs_code: string;
  description: string;
  unit: string | null;
  duty_rate: number;
  excise_rate: number;
  vat_rate: number;
  surtax_rate: number;
  withholding_rate: number;
}

export interface UploadedDocument {
  id: string;
  kind: DocumentKind | "manual"; // "manual": typed in, no file
  filename: string;
  content_type: string;
  size_bytes: number;
  uploaded_at: string;
}

export interface Shipment {
  id: string;
  reference: string | null;
  status: string;
  created_at: string;
  /** ISO code of the country the goods are imported into. */
  destination: string;
  documents: UploadedDocument[];
}

export const ETHIOPIA = "ET";

export interface Country {
  code: string;
  name: string;
  /** Full treatment (every tax, permits, process); otherwise duty only. */
  full: boolean;
  /** Whether duty rates exist for the country. */
  duty_data: boolean;
}

let countriesPromise: Promise<Country[]> | null = null;

/** Every country, Ethiopia first; loaded once. */
export function getCountries(): Promise<Country[]> {
  countriesPromise ??= request<Country[]>("/countries")
    .then((list) => [...list.filter((c) => c.code === ETHIOPIA), ...list.filter((c) => c.code !== ETHIOPIA)])
    .catch((err) => {
      countriesPromise = null;
      throw err;
    });
  return countriesPromise;
}

export function setDestination(shipmentId: string, country: string): Promise<Shipment> {
  return request(`/shipments/${shipmentId}/destination`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ country }),
  });
}

/** An amount as typed ("50,000.00", "1 200") as the API wants it ("50000.00"); undefined when empty. */
export function cleanAmount(text: string): string | undefined {
  const cleaned = text.replace(/[,\s]/g, "");
  return cleaned === "" ? undefined : cleaned;
}

/** The API's error text; for validation errors, each field and why, e.g. "insurance: Input should be a valid decimal". */
function errorDetail(detail: unknown): string | null {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length) {
    return detail
      .map((e: { loc?: unknown[]; msg?: string }) => `${String(e.loc?.[e.loc.length - 1] ?? "value")}: ${e.msg ?? "invalid"}`)
      .join("; ");
  }
  return null;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, withAuth(init));
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      message = errorDetail(body.detail) ?? message;
    } catch {
      // keep the generic message
    }
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}

export function createShipment(reference?: string, destination: string = ETHIOPIA): Promise<Shipment> {
  return request("/shipments", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ reference: reference || null, destination }),
  });
}

export function uploadDocument(shipmentId: string, file: File, kind: DocumentKind): Promise<UploadedDocument> {
  const form = new FormData();
  form.append("file", file);
  form.append("kind", kind);
  return request(`/shipments/${shipmentId}/documents`, { method: "POST", body: form });
}

export function getShipment(shipmentId: string): Promise<Shipment> {
  return request(`/shipments/${shipmentId}`);
}

export function searchTariff(query: string): Promise<TariffLine[]> {
  return request(`/tariff/search?q=${encodeURIComponent(query)}&limit=20`);
}

export interface LineItem {
  description: string;
  quantity: number | null;
  unit: string | null;
  unit_price: number | null;
  total_price: number | null;
  hs_code_on_document: string | null;
  country_of_origin: string | null;
  net_weight_kg: number | null;
  gross_weight_kg: number | null;
}

export interface InvoiceData {
  document_type: "commercial_invoice" | "proforma_invoice" | "packing_list" | "other";
  invoice_number: string | null;
  invoice_date: string | null;
  seller: { name: string | null; country: string | null };
  buyer: { name: string | null; country: string | null };
  currency: string | null;
  incoterm: string | null;
  country_of_origin: string | null;
  freight_cost: number | null;
  insurance_cost: number | null;
  invoice_total: number | null;
  transport_mode?: "sea" | "air" | "road" | null;
  line_items: LineItem[];
  warnings: string[];
}

export interface Extraction {
  document_id: string;
  model: string;
  data: InvoiceData;
  created_at: string;
}

export function extractDocument(shipmentId: string, documentId: string): Promise<Extraction> {
  return request(`/shipments/${shipmentId}/documents/${documentId}/extract`, { method: "POST" });
}

export interface Classification {
  description: string;
  hs_code: string;
  tariff_description: string;
  confidence: "high" | "medium" | "low";
  reasoning: string;
  alternatives: { hs_code: string; reason_rejected: string }[];
  questions: string[];
  duty_rate: number;
  excise_rate: number;
  vat_rate: number;
  surtax_rate: number;
  withholding_rate: number;
  model: string;
  steps: { tool: string; input: Record<string, unknown> }[];
}

export interface LineClassification {
  item_index: number;
  result: Classification | null;
  error: string | null;
  review: LineReview | null;
}

export function classifyDocument(shipmentId: string, documentId: string): Promise<LineClassification[]> {
  return request(`/shipments/${shipmentId}/documents/${documentId}/classify`, { method: "POST" });
}

// Money amounts arrive as decimal strings so no precision is lost.
export interface Tax {
  code: string;
  name: string;
  rate: string;
  base: string;
  amount: string;
  formula: string;
}

export interface LineEstimate {
  index: number;
  description: string;
  hs_code: string;
  value: string;
  freight_share: string;
  internal_freight_share: string;
  other_costs_share: string;
  deductions_share: string;
  insurance_share: string;
  cif_foreign: string;
  cif_etb: string;
  taxes: Tax[];
  final_taxes: string;
  withholding: string;
  total_payable: string;
}

export interface ValuationNote {
  invoice_value: string; // invoice currency
  external_freight: string; // invoice currency
  internal_freight: string; // invoice currency
  insurance: string; // birr
  other_costs: string; // invoice currency
  deductions: string; // invoice currency
  total_costs: string; // birr
  customs_value: string; // birr
}

export interface Estimate {
  currency: string;
  exchange_rate: string;
  rate_date: string | null;
  incoterm: string | null;
  goods_value: string;
  freight: string;
  internal_freight: string;
  other_costs: string;
  deductions: string;
  insurance: string;
  cif_foreign: string;
  cif_etb: string;
  /** The costs that make up the customs value, as on the eCMS valuation note. */
  valuation: ValuationNote;
  lines: LineEstimate[];
  totals: { code: string; name: string; amount: string }[];
  final_taxes: string;
  withholding: string;
  total_payable: string;
  warnings: string[];
  assumptions: string[];
}

export interface EstimateOptions {
  freight?: string;
  internal_freight?: string;
  other_costs?: string;
  deductions?: string;
  insurance?: string;
  incoterm?: string;
  hs_codes?: Record<number, string>;
}

export function estimateDocument(shipmentId: string, documentId: string, options: EstimateOptions): Promise<Estimate> {
  return request(`/shipments/${shipmentId}/documents/${documentId}/estimate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(options),
  });
}

export interface WorldLine {
  index: number;
  description: string;
  hs_code: string; // 6 digits
  value: string;
  freight_share: string;
  insurance_share: string;
  customs_value: string;
  rate: string | null; // percent; null when the tariff has no rate
  rate_min: string | null;
  rate_max: string | null;
  duty: string;
  vat_base: string;
  vat: string;
  total: string; // duty + VAT
  note: string | null;
}

/** Duty (WITS rates) and VAT at the standard rate, for a country other than Ethiopia, in the invoice currency. */
export interface WorldEstimate {
  country: string;
  country_name: string;
  currency: string;
  incoterm: string | null;
  valuation_basis: "CIF" | "FOB";
  tariff_year: number | null;
  goods_value: string;
  freight: string;
  insurance: string;
  customs_value: string;
  lines: WorldLine[];
  duty: string;
  vat_rate: string | null; // percent; null when unknown
  vat_base_rule: string;
  vat: string;
  total: string; // duty + VAT
  warnings: string[];
  assumptions: string[];
  source_title: string;
  source_url: string;
  vat_source_title: string;
  vat_source_url: string;
  // In the country's own currency, at the day's market rate (null when not available).
  local_currency: string | null;
  local_rate: string | null;
  local_rate_date: string | null;
  local_rate_source: string | null;
  local_customs_value: string | null;
  local_duty: string | null;
  local_vat: string | null;
  local_total: string | null;
}

export function worldEstimateDocument(
  shipmentId: string,
  documentId: string,
  options: EstimateOptions,
): Promise<WorldEstimate> {
  return request(`/shipments/${shipmentId}/documents/${documentId}/world-estimate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(options),
  });
}

export interface ChecklistRequirement {
  id: string;
  kind: "document" | "permit" | "prohibited" | "conformity" | "note";
  agency: string;
  title: string;
  requirements: string[];
  note: string | null;
  confidence: "high" | "medium" | "low";
  sources: { title: string; url: string }[];
  lines: number[];
  forms: { form_code: string; form_name: string; documents: { name: string; required: boolean }[] }[];
}

export interface Checklist {
  general: ChecklistRequirement[];
  goods: ChecklistRequirement[];
  unclassified_lines: number[];
  disclaimer: string;
}

export function getChecklist(shipmentId: string, documentId: string): Promise<Checklist> {
  return request(`/shipments/${shipmentId}/documents/${documentId}/checklist`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({}),
  });
}

export interface LineReview {
  item_index: number;
  hs_code: string;
  note: string | null;
  reviewed_at: string;
}

export function getClassifications(shipmentId: string, documentId: string): Promise<LineClassification[]> {
  return request(`/shipments/${shipmentId}/documents/${documentId}/classifications`);
}

export function reviewHsCode(
  shipmentId: string,
  documentId: string,
  itemIndex: number,
  hsCode: string,
): Promise<LineReview> {
  return request(`/shipments/${shipmentId}/documents/${documentId}/lines/${itemIndex}/hs-code`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ hs_code: hsCode }),
  });
}

export async function clearHsCodeReview(shipmentId: string, documentId: string, itemIndex: number): Promise<void> {
  const response = await fetch(
    `${API_URL}/shipments/${shipmentId}/documents/${documentId}/lines/${itemIndex}/hs-code`,
    withAuth({ method: "DELETE" }),
  );
  if (!response.ok) throw new Error(`Request failed (${response.status})`);
}

export async function downloadReport(shipmentId: string, documentId: string, options: EstimateOptions): Promise<void> {
  const response = await fetch(
    `${API_URL}/shipments/${shipmentId}/documents/${documentId}/report`,
    withAuth({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(options) }),
  );
  if (!response.ok) {
    let message = `Report failed (${response.status})`;
    try {
      const body = await response.json();
      message = errorDetail(body.detail) ?? message;
    } catch {
      // keep the generic message
    }
    throw new Error(message);
  }
  const disposition = response.headers.get("content-disposition") ?? "";
  const filename = /filename="([^"]+)"/.exec(disposition)?.[1] ?? "clearpath-report.pdf";
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

// --- shipping process -------------------------------------------------------------

export type TransportMode = "sea" | "air" | "road";

export interface ProcessStage {
  id: string;
  phase: "Before shipping" | "In transit" | "Clearance" | "Delivery";
  title: string;
  who: string;
  summary: string;
  actions: string[];
  documents: string[];
  typical: string | null;
  warning: string | null;
  status: "done" | "current" | "todo";
  done_on: string | null;
  note: string | null;
}

export interface ShippingProcess {
  mode: TransportMode;
  mode_label: string;
  modes: Record<TransportMode, string>;
  stages: ProcessStage[];
  done: number;
  total: number;
  current: string | null;
  blockers: string[];
  sources: { title: string; url: string }[];
  tracking: TrackedNumber[];
  live_tracking: boolean;
  disclaimer: string;
}

/** A tracking number from the carrier, checked and matched to its carrier by the API (tracking.py). */
export interface TrackedNumber {
  number: string;
  kind: "awb" | "container" | "bill_of_lading";
  kind_label: string;
  carrier_id: string | null;
  carrier_name: string | null;
  carrier_mode: "sea" | "air" | null;
  carrier_url: string | null;
  live: LiveStatus | null;
}

/** Status read from the live tracking provider (ShipsGo), in ClearPath's own shape (live_tracking.py). */
export interface LiveStatus {
  provider: string;
  status: string;
  status_label: string;
  origin: string | null;
  destination: string | null;
  eta: string | null;
  events: LiveEvent[];
  checked_at: string | null;
  error: string | null;
}

export interface LiveEvent {
  code: string;
  label: string;
  place: string | null;
  country: string | null;
  at: string | null;
  actual: boolean;
  transport: string | null;
}

export interface TrackingCarrier {
  id: string;
  name: string;
  mode: "sea" | "air";
}

function processPath(shipmentId: string, documentId: string, suffix = ""): string {
  return `/shipments/${shipmentId}/documents/${documentId}/process${suffix}`;
}

/** Freight, insurance and Incoterm as typed for the estimate, so the process quotes the same total. */
function costQuery(options: EstimateOptions): string {
  const params = new URLSearchParams();
  for (const key of ["freight", "internal_freight", "other_costs", "deductions", "insurance", "incoterm"] as const) {
    const value = options[key]?.trim();
    if (value) params.set(key, value);
  }
  const query = params.toString();
  return query ? `?${query}` : "";
}

export function getProcess(shipmentId: string, documentId: string, options: EstimateOptions): Promise<ShippingProcess> {
  return request(processPath(shipmentId, documentId) + costQuery(options));
}

export function setProcessMode(
  shipmentId: string,
  documentId: string,
  mode: TransportMode,
  options: EstimateOptions,
): Promise<ShippingProcess> {
  return request(processPath(shipmentId, documentId) + costQuery(options), {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mode }),
  });
}

export function markStageDone(
  shipmentId: string,
  documentId: string,
  stageId: string,
  doneOn: string | null,
  note: string | null,
  options: EstimateOptions,
): Promise<ShippingProcess> {
  return request(processPath(shipmentId, documentId, `/stages/${stageId}`) + costQuery(options), {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ done_on: doneOn || null, note: note || null }),
  });
}

export function getTrackingCarriers(): Promise<TrackingCarrier[]> {
  return request("/tracking/carriers");
}

/** Save a tracking number; adding the same number again with a carrier sets its carrier. */
export function addTrackingNumber(
  shipmentId: string,
  documentId: string,
  number: string,
  carrier: string | null,
  options: EstimateOptions,
): Promise<ShippingProcess> {
  return request(processPath(shipmentId, documentId, "/tracking") + costQuery(options), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ number, carrier }),
  });
}

/** Update the live status of the shipment's numbers; the API reads again only when stale unless forced. */
export function refreshTracking(
  shipmentId: string,
  documentId: string,
  options: EstimateOptions,
  force = false,
): Promise<ShippingProcess> {
  const query = costQuery(options);
  const forced = force ? `${query ? "&" : "?"}force=true` : "";
  return request(processPath(shipmentId, documentId, "/tracking/refresh") + query + forced, { method: "POST" });
}

/** Tracking numbers on their own, without an invoice (the Track shipment page). */
export interface TrackingList {
  tracking: TrackedNumber[];
  live_tracking: boolean;
}

export function getTrackingList(shipmentId: string): Promise<TrackingList> {
  return request(`/shipments/${shipmentId}/tracking`);
}

export function addToTrackingList(shipmentId: string, number: string, carrier: string | null): Promise<TrackingList> {
  return request(`/shipments/${shipmentId}/tracking`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ number, carrier }),
  });
}

export function refreshTrackingList(shipmentId: string, force = false): Promise<TrackingList> {
  return request(`/shipments/${shipmentId}/tracking/refresh${force ? "?force=true" : ""}`, { method: "POST" });
}

export function removeFromTrackingList(shipmentId: string, number: string): Promise<TrackingList> {
  return request(`/shipments/${shipmentId}/tracking/${encodeURIComponent(number)}`, { method: "DELETE" });
}

export function removeTrackingNumber(
  shipmentId: string,
  documentId: string,
  number: string,
  options: EstimateOptions,
): Promise<ShippingProcess> {
  return request(processPath(shipmentId, documentId, `/tracking/${encodeURIComponent(number)}`) + costQuery(options), {
    method: "DELETE",
  });
}

export function undoStage(
  shipmentId: string,
  documentId: string,
  stageId: string,
  options: EstimateOptions,
): Promise<ShippingProcess> {
  return request(processPath(shipmentId, documentId, `/stages/${stageId}`) + costQuery(options), { method: "DELETE" });
}

export function getHealth(): Promise<{ status: string; demo_mode: boolean }> {
  return request("/health");
}

// --- typed-in goods (no file, no AI) -------------------------------------------------

export interface ManualLine {
  description: string;
  quantity: number | null;
  unit: string | null;
  total_price: number;
  hs_code: string | null;
}

export interface ManualInvoice {
  currency: string;
  incoterm: string | null;
  country_of_origin: string | null;
  freight_cost: number | null;
  insurance_cost: number | null;
  line_items: ManualLine[];
}

export function createManualInvoice(
  shipmentId: string,
  invoice: ManualInvoice,
): Promise<{ document: UploadedDocument; extraction: Extraction }> {
  return request(`/shipments/${shipmentId}/manual-invoice`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(invoice),
  });
}

export interface ExchangeRate {
  rate_date: string;
  currency: string;
  name: string;
  rate_etb: number;
  per_units: number;
}

export function getLatestRates(): Promise<ExchangeRate[]> {
  return request("/exchange-rates/latest");
}

/** The note the API stores on an HS code taken from the invoice (backend printed_codes.py). */
export const PRINTED_NOTE = "printed on the invoice";
/** A printed code that fits several lines: the subheading's "Other" line was taken, for the user to check. */
export const PRINTED_OTHER_NOTE = "printed on the invoice; the subheading's Other line";

/** True when the line's code came from the invoice (exactly, or as the subheading's "Other" line). */
export function fromInvoice(note: string | null | undefined): boolean {
  return note === PRINTED_NOTE || note === PRINTED_OTHER_NOTE;
}

// --- accounts -------------------------------------------------------------------------------------------------

export interface User {
  id: string;
  email: string;
  name: string | null;
  created_at: string;
  plan: "trial" | "paid" | "expired";
  trial_ends_at: string;
  paid_until: string | null;
  days_left: number;
  has_password: boolean;
  has_google: boolean;
  is_admin?: boolean;
  credits?: number;
}

export interface AuthResult {
  token: string;
  user: User;
}

export interface AuthConfig {
  google_client_id: string | null;
  trial_days: number;
  password_reset?: boolean;
}

export function requestPasswordReset(email: string): Promise<{ detail: string }> {
  return postJson("/auth/forgot", { email });
}

export function resetPassword(token: string, password: string): Promise<AuthResult> {
  return postJson("/auth/reset", { token, password });
}

export interface MyShipment {
  id: string;
  reference: string | null;
  created_at: string;
  destination: string;
  document_id: string | null;
  filename: string | null;
}

function postJson<T>(path: string, body: unknown): Promise<T> {
  return request(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
}

export function getAuthConfig(): Promise<AuthConfig> {
  return request("/auth/config");
}

export function signUp(email: string, password: string, name: string): Promise<AuthResult> {
  return postJson("/auth/signup", { email, password, name: name || null });
}

export function signIn(email: string, password: string): Promise<AuthResult> {
  return postJson("/auth/login", { email, password });
}

export function signInWithGoogle(credential: string): Promise<AuthResult> {
  return postJson("/auth/google", { credential });
}

export async function signOutSession(): Promise<void> {
  await fetch(`${API_URL}/auth/logout`, withAuth({ method: "POST" }));
}

export function getMe(): Promise<User> {
  return request("/auth/me");
}

export function getMyShipments(): Promise<MyShipment[]> {
  return request("/me/shipments");
}

export function getExtraction(shipmentId: string, documentId: string): Promise<Extraction> {
  return request(`/shipments/${shipmentId}/documents/${documentId}/extraction`);
}

// --- paid plans (Chapa) ---------------------------------------------------------------------------------------

export type PlanId = "pack1" | "pack5" | "pack20" | "monthly" | "yearly";
export type PayCurrency = "ETB" | "USD";

export interface Plan {
  id: PlanId;
  kind: "credits" | "plan";
  name: string;
  days: number | null;
  credits: number | null;
  prices: Record<PayCurrency, string>;
}

export interface Plans {
  enabled: boolean; // Chapa
  telebirr: { number: string; name: string | null } | null;
  plans: Plan[];
}

export interface TelebirrPayment {
  id: number;
  receipt_no: string;
  plan: PlanId;
  amount: string;
  status: "paid" | "review" | "rejected";
  note: string | null;
  payer_name: string | null;
  paid_amount: string | null;
  created_at: string;
  user: User | null;
  email: string | null;
}

export function payByTelebirr(plan: PlanId, receiptNo: string): Promise<TelebirrPayment> {
  return postJson("/billing/telebirr", { plan, receipt_no: receiptNo });
}

export function getMyTelebirrPayments(): Promise<TelebirrPayment[]> {
  return request("/billing/telebirr");
}

export function getAdminTelebirr(): Promise<TelebirrPayment[]> {
  return request("/admin/telebirr");
}

export function decideTelebirr(id: number, approve: boolean): Promise<TelebirrPayment> {
  return postJson(`/admin/telebirr/${id}`, { approve });
}

export interface Payment {
  tx_ref: string;
  plan: PlanId;
  currency: PayCurrency;
  amount: string;
  status: "pending" | "paid" | "failed" | "mismatch";
  created_at: string;
  paid_at: string | null;
  user: User;
}

export function getPlans(): Promise<Plans> {
  return request("/billing/plans");
}

export function startCheckout(plan: PlanId, currency: PayCurrency): Promise<{ tx_ref: string; checkout_url: string }> {
  return postJson("/billing/checkout", { plan, currency });
}

export function getPayment(txRef: string): Promise<Payment> {
  return request(`/billing/payments/${encodeURIComponent(txRef)}`);
}

export function getPayments(): Promise<Payment[]> {
  return request("/billing/payments");
}
