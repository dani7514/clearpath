"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button, ErrorNote, Icon } from "@/components/ui";
import { startSession } from "@/lib/account";
import { requestPasswordReset, resetPassword } from "@/lib/api";

const field =
  "mt-1.5 block w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-emerald-600 focus:outline-none";

function Shell({ title, text, children }: { title: string; text: string; children: React.ReactNode }) {
  return (
    <div className="mx-auto w-full max-w-md px-4 py-10 sm:py-16">
      <div className="text-center">
        <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-700 text-white">
          <Icon.Logo className="h-6 w-6" />
        </span>
        <h1 className="mt-4 text-2xl font-semibold tracking-tight text-slate-900">{title}</h1>
        <p className="mt-1.5 text-sm text-slate-600">{text}</p>
      </div>
      <div className="mt-8 rounded-2xl bg-white p-6 shadow-sm ring-1 ring-slate-200">{children}</div>
      <p className="mt-6 text-center text-sm text-slate-600">
        Remembered it?{" "}
        <Link href="/signin" className="font-medium text-emerald-700 hover:underline">
          Sign in
        </Link>
      </p>
    </div>
  );
}

function Ask() {
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  if (sent) {
    return (
      <Shell title="Check your email" text={`If an account exists for ${email}, we've sent it a link.`}>
        <div className="space-y-3 text-sm text-slate-600">
          <p className="flex items-start gap-2">
            <Icon.Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
            Open the email from ClearPath and tap <span className="font-medium text-slate-900">Choose a new password</span>.
            The link works once, for an hour.
          </p>
          <p className="flex items-start gap-2">
            <Icon.Info className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" />
            Nothing after a few minutes? Look in the spam folder, or check the address and try again.
          </p>
          <button onClick={() => setSent(false)} className="font-medium text-emerald-700 hover:underline">
            Use another email
          </button>
        </div>
      </Shell>
    );
  }
  return (
    <Shell title="Forgot your password?" text="Enter your account's email and we'll send you a link to choose a new one.">
      <form
        className="space-y-4"
        onSubmit={async (event) => {
          event.preventDefault();
          setBusy(true);
          setError(null);
          try {
            await requestPasswordReset(email);
            setSent(true);
          } catch (err) {
            setError(err instanceof Error ? err.message : "Could not send the email.");
          } finally {
            setBusy(false);
          }
        }}
      >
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
        {error && <ErrorNote>{error}</ErrorNote>}
        <Button type="submit" loading={busy} className="w-full py-2.5">
          Send reset link
        </Button>
      </form>
    </Shell>
  );
}

function Choose() {
  const router = useRouter();
  const [token, setToken] = useState<string | null | undefined>(undefined);
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const found = new URLSearchParams(window.location.search).get("token");
    const timer = setTimeout(() => setToken(found)); // read after the first paint (static page)
    window.history.replaceState(null, "", window.location.pathname); // keep the token out of history
    return () => clearTimeout(timer);
  }, []);

  if (token === undefined) return <div className="mx-auto mt-16 h-64 w-full max-w-md animate-pulse rounded-2xl bg-slate-100" />;
  if (!token) {
    return (
      <Shell title="This link isn't complete" text="Open the link from the email again, or ask for a new one.">
        <Link
          href="/forgot-password"
          className="block rounded-xl bg-emerald-700 px-4 py-2.5 text-center text-sm font-semibold text-white hover:bg-emerald-800"
        >
          Send a new link
        </Link>
      </Shell>
    );
  }
  const mismatch = again.length > 0 && again !== password;
  return (
    <Shell title="Choose a new password" text="You'll be signed in, and signed out on your other devices.">
      <form
        className="space-y-4"
        onSubmit={async (event) => {
          event.preventDefault();
          if (password !== again) return setError("The two passwords are not the same.");
          setBusy(true);
          setError(null);
          try {
            startSession(await resetPassword(token, password));
            router.push("/account");
          } catch (err) {
            setError(err instanceof Error ? err.message : "Could not change the password.");
            setBusy(false);
          }
        }}
      >
        <label className="block text-sm font-medium text-slate-700">
          New password
          <span className="relative block">
            <input
              type={show ? "text" : "password"}
              required
              minLength={8}
              maxLength={200}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="new-password"
              placeholder="At least 8 characters"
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
        <label className="block text-sm font-medium text-slate-700">
          Type it again
          <input
            type={show ? "text" : "password"}
            required
            maxLength={200}
            value={again}
            onChange={(e) => setAgain(e.target.value)}
            autoComplete="new-password"
            className={field}
          />
          {mismatch && <span className="mt-1 block text-xs text-red-700">Not the same as above yet.</span>}
        </label>
        {error && (
          <div className="space-y-2">
            <ErrorNote>{error}</ErrorNote>
            {/expired|used/.test(error) && (
              <Link href="/forgot-password" className="text-sm font-medium text-emerald-700 hover:underline">
                Send a new link
              </Link>
            )}
          </div>
        )}
        <Button type="submit" loading={busy} className="w-full py-2.5">
          Save new password
        </Button>
      </form>
    </Shell>
  );
}

export default function PasswordReset({ step }: { step: "ask" | "choose" }) {
  return step === "ask" ? <Ask /> : <Choose />;
}
