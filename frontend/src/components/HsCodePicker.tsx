"use client";

import { useEffect, useId, useRef, useState } from "react";

import { cx, formatCode, Icon, Spinner } from "@/components/ui";
import { searchTariff, type TariffLine } from "@/lib/api";

interface Props {
  value: string;
  onChange: (text: string) => void;
  /** A tariff line was chosen from the list. */
  onPick: (code: string) => void;
  onCancel?: () => void;
  placeholder?: string;
  autoFocus?: boolean;
  className?: string;
}

/** Type an HS code or product words; matching tariff lines appear to pick from. */
export default function HsCodePicker({ value, onChange, onPick, onCancel, placeholder, autoFocus, className }: Props) {
  const [results, setResults] = useState<TariffLine[]>([]);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [active, setActive] = useState(0);
  const box = useRef<HTMLDivElement>(null);
  const listId = useId();
  const query = value.trim();

  // Search the tariff a moment after typing stops.
  useEffect(() => {
    if (query.length < 2) return;
    let cancelled = false;
    const timer = setTimeout(() => {
      setLoading(true);
      searchTariff(query)
        .then((lines) => {
          if (cancelled) return;
          setResults(lines.slice(0, 8));
          setActive(0);
        })
        .catch(() => !cancelled && setResults([]))
        .finally(() => !cancelled && setLoading(false));
    }, 300);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [query]);

  // Close the list when clicking elsewhere.
  useEffect(() => {
    function close(event: MouseEvent) {
      if (box.current && !box.current.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  function pick(line: TariffLine) {
    onChange(formatCode(line.hs_code));
    onPick(line.hs_code);
    setOpen(false);
  }

  const showList = open && query.length >= 2;

  return (
    <div ref={box} className={cx("relative", className)}>
      <div className="relative">
        <Icon.Search className="pointer-events-none absolute left-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
        <input
          autoFocus={autoFocus}
          value={value}
          onChange={(e) => {
            onChange(e.target.value);
            setOpen(true);
            if (e.target.value.trim().length < 2) setResults([]);
          }}
          onFocus={() => setOpen(true)}
          onKeyDown={(e) => {
            if (e.key === "Escape") {
              setOpen(false);
              onCancel?.();
            } else if (e.key === "ArrowDown") {
              e.preventDefault();
              setActive((i) => Math.min(i + 1, results.length - 1));
            } else if (e.key === "ArrowUp") {
              e.preventDefault();
              setActive((i) => Math.max(i - 1, 0));
            } else if (e.key === "Enter" && showList && results[active]) {
              e.preventDefault();
              pick(results[active]);
            }
          }}
          placeholder={placeholder ?? "Code or product, e.g. lipstick"}
          className="w-full rounded-md border border-slate-300 bg-white py-1.5 pl-7 pr-7 font-mono text-sm placeholder:font-sans placeholder:text-slate-400 focus:border-emerald-600 focus:outline-none"
          role="combobox"
          aria-controls={listId}
          aria-expanded={showList}
          aria-autocomplete="list"
        />
        {loading && <Spinner className="absolute right-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />}
      </div>
      {showList && (
        <ul
          id={listId}
          role="listbox"
          className="absolute left-0 z-30 mt-1 max-h-72 w-[28rem] max-w-[90vw] overflow-auto rounded-lg border border-slate-200 bg-white py-1 shadow-lg"
        >
          {results.length === 0 ? (
            <li className="px-3 py-2 text-sm text-slate-500">{loading ? "Searching the tariff…" : "No matching tariff lines."}</li>
          ) : (
            results.map((line, index) => (
              <li key={line.hs_code} role="option" aria-selected={index === active}>
                <button
                  type="button"
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => pick(line)}
                  onMouseEnter={() => setActive(index)}
                  className={cx("flex w-full items-start gap-3 px-3 py-2 text-left text-sm", index === active && "bg-emerald-50")}
                >
                  <span className="shrink-0 font-mono text-slate-900">{formatCode(line.hs_code)}</span>
                  <span className="min-w-0 flex-1 text-slate-600">{line.description}</span>
                  <span className="shrink-0 text-xs text-slate-400">duty {line.duty_rate}%</span>
                </button>
              </li>
            ))
          )}
        </ul>
      )}
    </div>
  );
}
