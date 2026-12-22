"use client";

import { useEffect, useState } from "react";

import { Icon } from "@/components/ui";

const BUILD = process.env.NEXT_PUBLIC_BUILD_ID ?? "dev";
const CHECK_EVERY = 15 * 60 * 1000;

/** An installed app stays open in the background for days: offer the newer version when one is live. */
export default function UpdateBanner() {
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let last = 0;
    async function check() {
      if (document.visibilityState !== "visible" || Date.now() - last < 60_000) return;
      last = Date.now();
      try {
        const response = await fetch(`/version.json?t=${Date.now()}`, { cache: "no-store" });
        const { build } = (await response.json()) as { build: string };
        if (build && build !== BUILD) setReady(true);
      } catch {
        // offline: check again later
      }
    }
    check();
    document.addEventListener("visibilitychange", check);
    const timer = window.setInterval(check, CHECK_EVERY);
    return () => {
      document.removeEventListener("visibilitychange", check);
      window.clearInterval(timer);
    };
  }, []);

  if (!ready) return null;
  return (
    <div className="fixed inset-x-0 top-[calc(4rem+env(safe-area-inset-top))] z-40 flex justify-center px-4">
      <div className="flex w-full max-w-md items-center gap-3 rounded-xl bg-slate-900 px-4 py-3 text-sm text-white shadow-lg">
        <Icon.Sparkles className="h-5 w-5 shrink-0 text-emerald-300" />
        <span className="flex-1">A new version of ClearPath is ready.</span>
        <button
          type="button"
          onClick={() => window.location.reload()}
          className="rounded-lg bg-emerald-500 px-3 py-1.5 font-medium text-slate-950 hover:bg-emerald-400"
        >
          Update
        </button>
        <button
          type="button"
          onClick={() => setReady(false)}
          aria-label="Not now"
          className="rounded-md p-1 text-slate-400 hover:text-white"
        >
          <Icon.Close className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}
