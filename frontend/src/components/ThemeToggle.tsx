"use client";

import { useEffect, useSyncExternalStore } from "react";

import { cx, Icon } from "@/components/ui";

export type Theme = "light" | "dark" | "system";

const KEY = "clearpath.theme";
const CHANGED = "clearpath:theme";
const ORDER: Theme[] = ["dark", "light", "system"];
const LABELS: Record<Theme, string> = { system: "Same as device", light: "Light", dark: "Dark" };

/** Runs before the page paints (in layout.tsx), so a dark page never flashes white. */
// Dark unless the user picked light, or the device's setting.
export const THEME_SCRIPT = `try{var t=localStorage.getItem("${KEY}");if(t!=="light"&&(t!=="system"||matchMedia("(prefers-color-scheme: dark)").matches))document.documentElement.classList.add("dark")}catch(e){document.documentElement.classList.add("dark")}`;

function stored(): Theme {
  try {
    const value = localStorage.getItem(KEY);
    return value === "light" || value === "system" ? value : "dark";
  } catch {
    return "dark";
  }
}

function apply(theme: Theme) {
  const dark = theme === "dark" || (theme === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.classList.toggle("dark", dark);
}

function subscribe(onChange: () => void) {
  window.addEventListener(CHANGED, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(CHANGED, onChange);
    window.removeEventListener("storage", onChange);
  };
}

/** Dark (the default), light, or the device's own setting. The choice is kept on this phone or browser. */
export default function ThemeToggle({ withLabel = false }: { withLabel?: boolean }) {
  const theme = useSyncExternalStore(subscribe, stored, () => "dark" as Theme);

  // Following the device: switch when the device switches (e.g. at night).
  useEffect(() => {
    apply(theme);
    if (theme !== "system") return;
    const media = matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => apply("system");
    media.addEventListener("change", onChange);
    return () => media.removeEventListener("change", onChange);
  }, [theme]);

  function next() {
    const chosen = ORDER[(ORDER.indexOf(theme) + 1) % ORDER.length];
    try {
      if (chosen === "dark") localStorage.removeItem(KEY); // the default
      else localStorage.setItem(KEY, chosen);
    } catch {
      // private mode: applies until the page is closed
    }
    apply(chosen);
    window.dispatchEvent(new Event(CHANGED));
  }

  const ThemeIcon = theme === "dark" ? Icon.Moon : theme === "light" ? Icon.Sun : Icon.Monitor;
  return (
    <button
      type="button"
      onClick={next}
      title={`Theme: ${LABELS[theme]}. Tap to change.`}
      aria-label={`Theme: ${LABELS[theme]}. Change theme`}
      className={cx(
        "flex items-center gap-2 rounded-lg text-slate-600 hover:bg-slate-100 hover:text-slate-900",
        withLabel ? "px-3 py-2 text-sm" : "h-9 w-9 justify-center",
      )}
    >
      <ThemeIcon className="h-5 w-5" />
      {withLabel && <span>{LABELS[theme]}</span>}
    </button>
  );
}
