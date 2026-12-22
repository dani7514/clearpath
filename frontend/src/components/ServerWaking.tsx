"use client";

import { useEffect, useState } from "react";

import { API_URL } from "@/lib/api";

const SHOW_AFTER = 2500; // a sleeping server takes 30 to 60 seconds; an awake one answers at once

/**
 * The free server sleeps after a quiet spell. Wake it as soon as the page opens, and say so while it starts,
 * instead of leaving buttons that seem not to work.
 */
export default function ServerWaking() {
  const [waking, setWaking] = useState(false);
  const [seconds, setSeconds] = useState(0);

  useEffect(() => {
    let done = false;
    const started = Date.now();
    const show = window.setTimeout(() => !done && setWaking(true), SHOW_AFTER);
    const tick = window.setInterval(() => setSeconds(Math.round((Date.now() - started) / 1000)), 1000);

    async function ping() {
      while (!done) {
        try {
          const response = await fetch(`${API_URL}/health`, { cache: "no-store" });
          if (response.ok) break;
        } catch {
          // still starting, or offline
        }
        await new Promise((resolve) => window.setTimeout(resolve, 3000));
        if (Date.now() - started > 180_000) break; // give up quietly after 3 minutes
      }
      done = true;
      window.clearTimeout(show);
      window.clearInterval(tick);
      setWaking(false);
    }
    ping();
    return () => {
      done = true;
      window.clearTimeout(show);
      window.clearInterval(tick);
    };
  }, []);

  if (!waking) return null;
  return (
    <div className="fixed inset-x-0 bottom-[calc(1rem+env(safe-area-inset-bottom))] z-40 flex justify-center px-4">
      <div
        role="status"
        className="flex w-full max-w-md items-center gap-3 rounded-xl bg-slate-900 px-4 py-3 text-sm text-white shadow-lg ring-1 ring-white/10"
      >
        <span className="h-5 w-5 shrink-0 animate-spin rounded-full border-2 border-emerald-300 border-t-transparent" />
        <span className="flex-1">
          <span className="font-medium">Starting ClearPath…</span>
          <span className="block text-xs text-slate-300">
            After a quiet spell this takes up to a minute{seconds > 3 ? ` (${seconds} s)` : ""}. You can look around
            meanwhile.
          </span>
        </span>
      </div>
    </div>
  );
}
