"use client";

import { useState } from "react";

import { Button, Card, cx, ErrorNote, formatCode, Icon } from "@/components/ui";
import { searchTariff, type TariffLine } from "@/lib/api";

const EXAMPLES = ["8517", "solar panels", "lip make-up", "sewing machines", "coffee"];

function Rate({ value }: { value: number }) {
  return <td className={cx("px-3 py-2.5 text-right tabular-nums", value === 0 ? "text-slate-300" : "text-slate-900")}>{value}%</td>;
}

export default function TariffSearch() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<TariffLine[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function search(text: string) {
    if (text.trim().length < 2) return;
    setQuery(text);
    setBusy(true);
    setError(null);
    try {
      setResults(await searchTariff(text.trim()));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Search failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <form
        onSubmit={(event) => {
          event.preventDefault();
          search(query);
        }}
        className="flex gap-2"
      >
        <div className="relative flex-1">
          <Icon.Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="HS code or words, e.g. 8517 or telephone"
            className="w-full rounded-lg border border-slate-300 bg-white py-2.5 pl-9 pr-3 text-sm shadow-sm focus:border-emerald-600 focus:outline-none"
          />
        </div>
        <Button type="submit" variant="dark" loading={busy}>
          Search
        </Button>
      </form>
      <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
        Try
        {EXAMPLES.map((example) => (
          <button
            key={example}
            type="button"
            onClick={() => search(example)}
            className="rounded-full bg-white px-2.5 py-1 text-slate-700 ring-1 ring-slate-200 hover:ring-emerald-300"
          >
            {example}
          </button>
        ))}
      </div>

      {error && <ErrorNote>{error}</ErrorNote>}

      {results !== null && (
        <Card className="overflow-hidden">
          {results.length === 0 ? (
            <p className="px-6 py-8 text-center text-sm text-slate-500">No tariff lines match. Try other words.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-slate-100 text-xs font-medium text-slate-500">
                    <th className="px-4 py-2.5 text-left">HS code</th>
                    <th className="px-3 py-2.5 text-left">Description</th>
                    <th className="px-3 py-2.5 text-right">Duty</th>
                    <th className="px-3 py-2.5 text-right">Excise</th>
                    <th className="px-3 py-2.5 text-right">VAT</th>
                    <th className="px-3 py-2.5 text-right">Surtax</th>
                    <th className="px-3 py-2.5 text-right">WHT</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {results.map((line) => (
                    <tr key={line.hs_code} className="hover:bg-slate-50">
                      <td className="whitespace-nowrap px-4 py-2.5 font-mono text-slate-900">{formatCode(line.hs_code)}</td>
                      <td className="px-3 py-2.5 text-slate-700">{line.description}</td>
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
        </Card>
      )}
    </div>
  );
}
