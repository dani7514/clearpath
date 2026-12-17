"use client";

import { useEffect, useState } from "react";

import { ETHIOPIA, getCountries, type Country } from "@/lib/api";

interface Props {
  value: string;
  onChange: (country: Country) => void;
  disabled?: boolean;
  id?: string;
  className?: string;
}

/** The country the goods are imported into: Ethiopia first, then every other country. */
export default function CountrySelect({ value, onChange, disabled, id, className }: Props) {
  const [countries, setCountries] = useState<Country[]>([]);

  useEffect(() => {
    let cancelled = false;
    getCountries()
      .then((list) => !cancelled && setCountries(list))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  const options = countries.length ? countries : [{ code: ETHIOPIA, name: "Ethiopia", full: true, duty_data: true }];
  return (
    <select
      id={id}
      value={value}
      disabled={disabled}
      onChange={(e) => {
        const country = options.find((c) => c.code === e.target.value);
        if (country) onChange(country);
      }}
      className={
        className ??
        "max-w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 focus:border-emerald-600 focus:outline-none"
      }
    >
      {options.map((country) => (
        <option key={country.code} value={country.code}>
          {country.name}
          {country.code === ETHIOPIA ? " (full estimate)" : country.duty_data ? "" : " (no duty data)"}
        </option>
      ))}
    </select>
  );
}
