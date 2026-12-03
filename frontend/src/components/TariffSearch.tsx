"use client";

import { useState } from "react";

import { searchTariff, type TariffLine } from "@/lib/api";

function formatCode(code: string): string {
  return code.length === 8 ? `${code.slice(0, 4)}.${code.slice(4, 6)}.${code.slice(6)}` : code;
}

function Rate({ value }: { value: number }) {
  return <td className={`px-3 py-2 text-right tabular-nums ${value === 0 ? "text-slate-400" : ""}`}>{value}%</td>;
}

export default function TariffSearch() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<TariffLine[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSearch(event: React.FormEvent) {
    event.preventDefault();
    if (query.trim().length < 2) return;
    setBusy(true);
    setError(null);
    try {
      setResults(await searchTariff(query.trim()));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Search failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
      <h2 className="text-lg font-semibold text-slate-900">Look up the official tariff</h2>
      <p className="mt-1 text-sm text-slate-600">Search by HS code (e.g. 8517) or words in the description.</p>

      <form onSubmit={handleSearch} className="mt-4 flex gap-2">
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="HS code or description"
          className="flex-1 rounded-lg border border-slate-300 px-3 py-2 focus:border-emerald-600 focus:outline-none"
        />
        <button
          type="submit"
          disabled={busy}
          className="rounded-lg bg-slate-900 px-4 py-2 font-medium text-white hover:bg-slate-700 disabled:bg-slate-300"
        >
          {busy ? "Searching…" : "Search"}
        </button>
      </form>

      {error && <p className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

      {results && results.length === 0 && (
        <p className="mt-4 text-sm text-slate-500">
          No lines found. Many tariff lines are described only as &quot;Other&quot;, so searching by code often works
          better. Finding the right code from a product description is what the HS agent (Phase 3) will do.
        </p>
      )}

      {results && results.length > 0 && (
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-3 py-2">HS code</th>
                <th className="px-3 py-2">Description</th>
                <th className="px-3 py-2 text-right">Duty</th>
                <th className="px-3 py-2 text-right">Excise</th>
                <th className="px-3 py-2 text-right">VAT</th>
                <th className="px-3 py-2 text-right">Surtax</th>
                <th className="px-3 py-2 text-right">WHT</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {results.map((line) => (
                <tr key={line.hs_code}>
                  <td className="whitespace-nowrap px-3 py-2 font-mono">{formatCode(line.hs_code)}</td>
                  <td className="px-3 py-2">{line.description}</td>
                  <Rate value={line.duty_rate} />
                  <Rate value={line.excise_rate} />
                  <Rate value={line.vat_rate} />
                  <Rate value={line.surtax_rate} />
                  <Rate value={line.withholding_rate} />
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
