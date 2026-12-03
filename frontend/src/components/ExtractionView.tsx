import type { InvoiceData } from "@/lib/api";

function num(value: number | null, digits = 2): string {
  return value === null ? "—" : value.toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: digits });
}

function Field({ label, value }: { label: string; value: string | null }) {
  return (
    <div>
      <dt className="text-xs uppercase tracking-wide text-slate-500">{label}</dt>
      <dd className="text-sm text-slate-900">{value || "—"}</dd>
    </div>
  );
}

export default function ExtractionView({ data }: { data: InvoiceData }) {
  return (
    <div className="mt-3 rounded-xl bg-slate-50 p-4">
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Field label="Invoice no." value={data.invoice_number} />
        <Field label="Date" value={data.invoice_date} />
        <Field label="Seller" value={[data.seller.name, data.seller.country].filter(Boolean).join(", ")} />
        <Field label="Origin" value={data.country_of_origin} />
        <Field label="Currency" value={data.currency} />
        <Field label="Incoterm" value={data.incoterm} />
        <Field label="Freight" value={data.freight_cost === null ? null : num(data.freight_cost)} />
        <Field label="Invoice total" value={data.invoice_total === null ? null : num(data.invoice_total)} />
      </dl>

      <div className="mt-4 overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-2 py-1.5">#</th>
              <th className="px-2 py-1.5">Description</th>
              <th className="px-2 py-1.5 text-right">Qty</th>
              <th className="px-2 py-1.5">Unit</th>
              <th className="px-2 py-1.5 text-right">Unit price</th>
              <th className="px-2 py-1.5 text-right">Total</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {data.line_items.map((item, index) => (
              <tr key={index}>
                <td className="px-2 py-1.5 text-slate-500">{index + 1}</td>
                <td className="px-2 py-1.5">{item.description}</td>
                <td className="px-2 py-1.5 text-right tabular-nums">{num(item.quantity, 3)}</td>
                <td className="px-2 py-1.5">{item.unit ?? "—"}</td>
                <td className="px-2 py-1.5 text-right tabular-nums">{num(item.unit_price)}</td>
                <td className="px-2 py-1.5 text-right tabular-nums">{num(item.total_price)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {data.warnings.length > 0 && (
        <ul className="mt-4 space-y-1 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
          {data.warnings.map((warning, index) => (
            <li key={index}>⚠ {warning}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
