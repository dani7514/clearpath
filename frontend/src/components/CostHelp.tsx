import { cx, Icon } from "@/components/ui";

// Same groups as the estimate (backend/clearpath/duty.py).
const INCLUDES_BOTH = ["CIF", "CIP"];
const DELIVERED = ["DAP", "DPU", "DDP"];
const INCLUDES_FREIGHT = ["CFR", "CPT"];
const INCLUDES_NEITHER = ["EXW", "FCA", "FAS", "FOB"];

const WHERE_FREIGHT = "the freight forwarder's or shipping line's quote or invoice";
const whereInsurance = (country: string) =>
  country === "Ethiopia" ? "your insurance certificate or quote from an Ethiopian insurer" : "your insurance certificate or quote";

interface Hint {
  needed: boolean;
  text: string;
}

/** What to enter for freight and insurance on a given Incoterm. */
export function costHints(incoterm: string, country = "Ethiopia"): { freight: Hint; insurance: Hint } {
  const term = incoterm.trim().toUpperCase();
  const WHERE_INSURANCE = whereInsurance(country);
  const included = (what: string): Hint => ({ needed: false, text: `already included in ${term} prices, leave ${what} empty` });
  if (INCLUDES_BOTH.includes(term) || DELIVERED.includes(term)) {
    return { freight: included("it"), insurance: included("it") };
  }
  if (INCLUDES_FREIGHT.includes(term)) {
    return { freight: included("it"), insurance: { needed: true, text: `not included in ${term} prices: see ${WHERE_INSURANCE}` } };
  }
  if (INCLUDES_NEITHER.includes(term)) {
    return {
      freight: { needed: true, text: `not included in ${term} prices: see ${WHERE_FREIGHT}` },
      insurance: { needed: true, text: `not included in ${term} prices: see ${WHERE_INSURANCE}` },
    };
  }
  return {
    freight: { needed: true, text: `unless your price already includes it, see ${WHERE_FREIGHT}` },
    insurance: { needed: true, text: `unless your price already includes it, see ${WHERE_INSURANCE}` },
  };
}

/** A short note under the freight and insurance fields, following the Incoterm. */
export default function CostHelp({
  incoterm,
  className,
  country = "Ethiopia",
}: {
  incoterm: string;
  className?: string;
  /** The country the goods are imported into. */
  country?: string;
}) {
  const hints = costHints(incoterm, country);
  const rows: [string, Hint][] = [
    ["Freight", hints.freight],
    ["Insurance", hints.insurance],
  ];
  return (
    <div className={cx("space-y-1 rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600", className)}>
      {rows.map(([label, hint]) => (
        <p key={label} className="flex items-start gap-1.5">
          {hint.needed ? (
            <Icon.Info className="mt-px h-3.5 w-3.5 shrink-0 text-amber-600" />
          ) : (
            <Icon.Check className="mt-px h-3.5 w-3.5 shrink-0 text-emerald-600" />
          )}
          <span>
            <span className="font-medium text-slate-700">{label}:</span> {hint.text}.
          </span>
        </p>
      ))}
      {(hints.freight.needed || hints.insurance.needed) && (
      <p className="pl-5 text-slate-500">
        Not known yet? Leave them empty: the estimate warns that it is too low, and you can add them later and
        recalculate.
      </p>
      )}
      {DELIVERED.includes(incoterm.trim().toUpperCase()) && (
        <p className="pl-5 text-slate-500">
          {incoterm.trim().toUpperCase()} prices may also include delivery inside {country}, so the real customs value
          can be lower than this estimate.
        </p>
      )}
    </div>
  );
}
