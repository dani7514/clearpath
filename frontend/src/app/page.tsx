import TariffSearch from "@/components/TariffSearch";
import UploadForm from "@/components/UploadForm";

export default function Home() {
  return (
    <main className="mx-auto w-full max-w-4xl flex-1 px-6 py-12">
      <header>
        <p className="text-sm font-semibold uppercase tracking-wide text-emerald-700">ClearPath</p>
        <h1 className="mt-2 text-3xl font-bold text-slate-900 sm:text-4xl">
          Clear your imports into Ethiopia with confidence
        </h1>
        <p className="mt-3 max-w-2xl text-slate-600">
          Upload a commercial invoice to get suggested HS codes, a duty and tax estimate, and the documents and
          permits you need, all based on the official Ethiopian customs tariff.
        </p>
      </header>

      <div className="mt-10 grid gap-6">
        <UploadForm />
        <TariffSearch />
      </div>

      <footer className="mt-12 text-xs text-slate-500">
        Estimates only. Final classification and duties are decided by the Ethiopian Customs Commission. Tariff data
        from the Ethiopian Electronic Single Window.
      </footer>
    </main>
  );
}
