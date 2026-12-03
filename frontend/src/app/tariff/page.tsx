import type { Metadata } from "next";

import TariffSearch from "@/components/TariffSearch";

export const metadata: Metadata = {
  title: "Tariff lookup · ClearPath",
};

export default function TariffPage() {
  return (
    <div className="mx-auto w-full max-w-5xl px-4 py-10 sm:px-6">
      <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Tariff lookup</h1>
      <p className="mt-1 text-sm text-slate-600">
        All 7,667 lines of the Ethiopian customs tariff with their duty, excise, VAT, surtax and withholding rates,
        from the Electronic Single Window.
      </p>
      <div className="mt-6">
        <TariffSearch />
      </div>
    </div>
  );
}
