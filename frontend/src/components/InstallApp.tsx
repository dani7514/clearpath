"use client";

import { useEffect, useState, useSyncExternalStore } from "react";

import { Icon } from "@/components/ui";

/** The browser's install prompt (Chrome, Edge, Samsung Internet; not in the standard DOM types yet). */
interface InstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

function standalone(): boolean {
  return (
    window.matchMedia("(display-mode: standalone)").matches ||
    (navigator as Navigator & { standalone?: boolean }).standalone === true
  );
}

function iosSafari(): boolean {
  const ua = navigator.userAgent;
  const ios = /iPhone|iPad|iPod/.test(ua) || (ua.includes("Macintosh") && navigator.maxTouchPoints > 1);
  return ios && !/CriOS|FxiOS|EdgiOS/.test(ua);
}

const noSubscribe = () => () => undefined;

/** Registers the service worker, and offers to install ClearPath as an app when the browser allows it. */
export default function InstallApp() {
  const [prompt, setPrompt] = useState<InstallPromptEvent | null>(null);
  // iPhone and iPad Safari have no install prompt: show the Add to Home Screen steps instead.
  const ios = useSyncExternalStore(noSubscribe, () => iosSafari() && !standalone(), () => false);
  const [showSteps, setShowSteps] = useState(false);

  useEffect(() => {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js", { scope: "/", updateViaCache: "none" }).catch(() => undefined);
    }
    if (standalone()) return; // already running as the app
    const onPrompt = (event: Event) => {
      event.preventDefault(); // show our button instead of the browser's mini bar
      setPrompt(event as InstallPromptEvent);
    };
    const onInstalled = () => setPrompt(null);
    window.addEventListener("beforeinstallprompt", onPrompt);
    window.addEventListener("appinstalled", onInstalled);
    return () => {
      window.removeEventListener("beforeinstallprompt", onPrompt);
      window.removeEventListener("appinstalled", onInstalled);
    };
  }, []);

  async function install() {
    if (!prompt) return;
    await prompt.prompt();
    await prompt.userChoice;
    setPrompt(null); // the event can be used only once
  }

  const button =
    "inline-flex items-center gap-1.5 rounded-md border border-emerald-200 bg-emerald-50 px-2.5 py-1.5 text-xs font-medium text-emerald-800 hover:bg-emerald-100";

  if (prompt) {
    return (
      <button type="button" onClick={install} className={button}>
        <Icon.Download className="h-3.5 w-3.5" />
        Install app
      </button>
    );
  }
  if (!ios) return null;
  return (
    <div className="relative">
      <button type="button" onClick={() => setShowSteps(!showSteps)} className={button} aria-expanded={showSteps}>
        <Icon.Download className="h-3.5 w-3.5" />
        Install app
      </button>
      {showSteps && (
        <div className="absolute right-0 top-full z-30 mt-2 w-64 rounded-xl bg-white p-4 text-sm text-slate-700 shadow-lg ring-1 ring-slate-200">
          <p className="font-medium text-slate-900">Add ClearPath to your Home Screen</p>
          <ol className="mt-2 list-decimal space-y-1 pl-4">
            <li>Tap the Share button in Safari</li>
            <li>Choose &ldquo;Add to Home Screen&rdquo;</li>
            <li>Tap &ldquo;Add&rdquo;</li>
          </ol>
        </div>
      )}
    </div>
  );
}
