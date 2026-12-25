"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Button, ErrorNote, Icon } from "@/components/ui";
import { startSession } from "@/lib/account";
import { getAuthConfig, signIn, signInWithGoogle, signUp, type AuthConfig } from "@/lib/api";

const field =
  "mt-1.5 block w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-emerald-600 focus:outline-none";

interface GoogleId {
  initialize: (options: { client_id: string; callback: (response: { credential: string }) => void }) => void;
  renderButton: (element: HTMLElement, options: Record<string, unknown>) => void;
}

declare global {
  interface Window {
    google?: { accounts: { id: GoogleId } };
  }
}

/** Where to go after signing in: ?next=/path on this site, else the shipment tool. */
function nextPath(): string {
  const next = new URLSearchParams(window.location.search).get("next");
  return next && next.startsWith("/") && !next.startsWith("//") ? next : "/shipment";
}

function GoogleButton({ clientId, onCredential }: { clientId: string; onCredential: (credential: string) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const callback = useRef(onCredential);
  useEffect(() => {
    callback.current = onCredential;
  });

  useEffect(() => {
    function render() {
      if (!window.google || !box.current) return;
      window.google.accounts.id.initialize({ client_id: clientId, callback: (r) => callback.current(r.credential) });
      window.google.accounts.id.renderButton(box.current, {
        theme: document.documentElement.classList.contains("dark") ? "filled_black" : "outline",
        size: "large",
        shape: "pill",
        text: "continue_with",
        locale: "en", // the site is in English; otherwise it follows the browser's language
        width: Math.min(box.current.offsetWidth || 360, 400),
      });
    }
    if (window.google) return render();
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.onload = render;
    document.head.appendChild(script);
  }, [clientId]);

  // color-scheme light: in dark mode Google's frame would otherwise get an opaque white background
  return <div ref={box} className="flex min-h-11 w-full justify-center [color-scheme:light]" />;
}

export default function AuthForm({ mode }: { mode: "signin" | "signup" }) {
  const router = useRouter();
  const [config, setConfig] = useState<AuthConfig | null>(null);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const signup = mode === "signup";

  useEffect(() => {
    getAuthConfig().then(setConfig, () => setConfig({ google_client_id: null, trial_days: 14 }));
  }, []);

  async function finish(action: () => ReturnType<typeof signIn>) {
    setBusy(true);
    setError(null);
    try {
      startSession(await action());
      router.push(nextPath());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not sign in.");
      setBusy(false);
    }
  }

  const trialDays = config?.trial_days ?? 14;
  return (
    <div className="mx-auto w-full max-w-md px-4 py-10 sm:py-16">
      <div className="text-center">
        <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-700 text-white">
          <Icon.Logo className="h-6 w-6" />
        </span>
        <h1 className="mt-4 text-2xl font-semibold tracking-tight text-slate-900">
          {signup ? "Create your account" : "Welcome back"}
        </h1>
        <p className="mt-1.5 text-sm text-slate-600">
          {signup
            ? `Free for ${trialDays} days. No card needed to start.`
            : "Sign in to see your shipments and estimates."}
        </p>
      </div>

      <div className="mt-8 rounded-2xl bg-white p-6 shadow-sm ring-1 ring-slate-200">
        {config?.google_client_id && (
          <>
            <GoogleButton
              clientId={config.google_client_id}
              onCredential={(credential) => finish(() => signInWithGoogle(credential))}
            />
            <div className="my-5 flex items-center gap-3 text-xs text-slate-400">
              <span className="h-px flex-1 bg-slate-200" />
              or with email
              <span className="h-px flex-1 bg-slate-200" />
            </div>
          </>
        )}

        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault();
            finish(() => (signup ? signUp(email, password, name) : signIn(email, password)));
          }}
        >
          {signup && (
            <label className="block text-sm font-medium text-slate-700">
              Name
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                autoComplete="name"
                maxLength={100}
                placeholder="Your name or company"
                className={field}
              />
            </label>
          )}
          <label className="block text-sm font-medium text-slate-700">
            Email
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              autoComplete="email"
              maxLength={254}
              placeholder="you@company.com"
              className={field}
            />
          </label>
          <label className="block text-sm font-medium text-slate-700">
            <span className="flex items-center justify-between">
              Password
              {!signup && config?.password_reset && (
                <Link href="/forgot-password" className="text-xs font-medium text-emerald-700 hover:underline">
                  Forgot password?
                </Link>
              )}
            </span>
            <span className="relative block">
              <input
                type={show ? "text" : "password"}
                required
                minLength={signup ? 8 : undefined}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete={signup ? "new-password" : "current-password"}
                maxLength={200}
                placeholder={signup ? "At least 8 characters" : ""}
                className={`${field} pr-16`}
              />
              <button
                type="button"
                onClick={() => setShow(!show)}
                className="absolute inset-y-0 right-0 mt-1.5 px-3.5 text-xs font-medium text-slate-500 hover:text-slate-900"
              >
                {show ? "Hide" : "Show"}
              </button>
            </span>
          </label>

          {error && <ErrorNote>{error}</ErrorNote>}

          <Button type="submit" loading={busy} className="w-full py-2.5">
            {signup ? "Create account" : "Sign in"}
          </Button>
        </form>
      </div>

      <p className="mt-6 text-center text-sm text-slate-600">
        {signup ? "Already have an account? " : "New to ClearPath? "}
        <Link
          href={signup ? "/signin" : "/signup"}
          className="font-medium text-emerald-700 hover:underline"
        >
          {signup ? "Sign in" : `Start your ${trialDays}-day free trial`}
        </Link>
      </p>
    </div>
  );
}
