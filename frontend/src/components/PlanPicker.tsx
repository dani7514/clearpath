"use client";

import { useEffect, useState } from "react";

import { Icon } from "@/components/ui";
import { updateUser } from "@/lib/account";
import {
  getPayment,
  getPlans,
  startCheckout,
  type PayCurrency,
  type Payment,
  type PlanId,
  type Plans,
  type User,
} from "@/lib/api";

const METHODS: Record<PayCurrency, { label: string; hint: string }> = {
  ETB: { label: "Birr", hint: "Telebirr, CBE Birr, M-Pesa, Ethiopian bank cards" },
  USD: { label: "US dollars", hint: "Visa, Mastercard and other international cards" },
};

function money(amount: string, currency: PayCurrency): string {
  const n = Number(amount);
  const text = n.toLocaleString("en-US", { maximumFractionDigits: n % 1 ? 2 : 0 });
  return currency === "USD" ? `$${text}` : `${text} ETB`;
}

function day(value: string): string {
  return new Date(value).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
}

/** The result of coming back from Chapa: /account/?payment=<tx_ref>. Asks the API until Chapa has settled it. */
function PaymentResult({ txRef, onDone }: { txRef: string; onDone: () => void }) {
  const [payment, setPayment] = useState<Payment | null>(null);
  const [gaveUp, setGaveUp] = useState(false);

  useEffect(() => {
    let stop = false;
    let tries = 0;
    async function check() {
      try {
        const found = await getPayment(txRef);
        if (stop) return;
        setPayment(found);
        updateUser(found.user);
        if (found.status !== "pending") return;
      } catch {
        // try again
      }
      tries += 1;
      if (tries >= 20) setGaveUp(true);
      else setTimeout(check, 3000);
    }
    void check();
    return () => {
      stop = true;
    };
  }, [txRef]);

  const status = payment?.status ?? "pending";
  const tone =
    status === "paid"
      ? "bg-emerald-50 text-emerald-900 ring-emerald-200"
      : status === "pending"
        ? "bg-sky-50 text-sky-900 ring-sky-200"
        : "bg-amber-50 text-amber-900 ring-amber-200";
  return (
    <div className={`flex items-start gap-3 rounded-xl p-4 text-sm ring-1 ring-inset ${tone}`}>
      {status === "paid" ? (
        <Icon.Check className="mt-0.5 h-5 w-5 shrink-0" />
      ) : status === "pending" ? (
        <span className="mt-0.5 h-5 w-5 shrink-0 animate-spin rounded-full border-2 border-sky-300 border-t-sky-700" />
      ) : (
        <Icon.Alert className="mt-0.5 h-5 w-5 shrink-0" />
      )}
      <div className="min-w-0 flex-1">
        <p className="font-semibold">
          {status === "paid" && "Payment received. Thank you!"}
          {status === "pending" && (gaveUp ? "Chapa hasn't confirmed the payment yet" : "Checking your payment with Chapa…")}
          {status === "failed" && "The payment didn't go through"}
          {status === "mismatch" && "We received a different amount than expected"}
        </p>
        <p className="mt-0.5">
          {status === "paid" &&
            payment?.user.paid_until &&
            `Your ${payment.plan} plan runs until ${day(payment.user.paid_until)}.`}
          {status === "pending" &&
            (gaveUp
              ? "If money left your account, it will show here once Chapa confirms it. Reload this page in a few minutes."
              : "This takes a few seconds.")}
          {status === "failed" && "No money was taken. You can try again below."}
          {status === "mismatch" && `Keep your Chapa receipt and contact us with reference ${txRef}.`}
        </p>
      </div>
      {status !== "pending" && (
        <button onClick={onDone} className="shrink-0 rounded-lg p-1 opacity-70 hover:opacity-100" aria-label="Close">
          <Icon.Close className="h-4 w-4" />
        </button>
      )}
    </div>
  );
}

export default function PlanPicker({ user }: { user: User }) {
  const [plans, setPlans] = useState<Plans | null>(null);
  const [currency, setCurrency] = useState<PayCurrency>("ETB");
  const [busy, setBusy] = useState<PlanId | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [txRef, setTxRef] = useState<string | null>(null);

  useEffect(() => {
    const ref = new URLSearchParams(window.location.search).get("payment");
    getPlans()
      .then(setPlans)
      .catch(() => setError("Plans could not be loaded. Check your connection and reload."))
      .finally(() => {
        if (ref) setTxRef(ref);
      });
  }, []);

  function closeResult() {
    setTxRef(null);
    window.history.replaceState(null, "", window.location.pathname);
  }

  async function pay(plan: PlanId) {
    setBusy(plan);
    setError(null);
    try {
      const { checkout_url } = await startCheckout(plan, currency);
      window.location.assign(checkout_url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "The payment could not be started");
      setBusy(null);
    }
  }

  const monthly = plans?.plans.find((p) => p.id === "monthly");
  const extends_ = user.plan === "expired" ? "starting today" : user.plan === "trial" ? "after your trial" : "after your current plan";

  return (
    <section id="plans" className="space-y-5 rounded-2xl bg-white p-6 shadow-sm ring-1 ring-slate-200">
      {txRef && <PaymentResult txRef={txRef} onDone={closeResult} />}

      <div>
        <h2 className="font-semibold text-slate-900">{user.plan === "paid" ? "Add more time" : "Choose a plan"}</h2>
        <p className="mt-1 text-sm text-slate-600">
          Pay once, no automatic renewal. The time is added {extends_}, so you never lose days.
        </p>
      </div>

      <div className="grid grid-cols-2 gap-2 rounded-xl bg-slate-100 p-1" role="radiogroup" aria-label="Pay in">
        {(Object.keys(METHODS) as PayCurrency[]).map((c) => (
          <button
            key={c}
            role="radio"
            aria-checked={currency === c}
            onClick={() => setCurrency(c)}
            className={`rounded-lg px-3 py-2 text-left transition ${
              currency === c ? "bg-white shadow-sm ring-1 ring-slate-200" : "hover:bg-white/60"
            }`}
          >
            <span className="block text-sm font-semibold text-slate-900">{METHODS[c].label}</span>
            <span className="block text-xs text-slate-500">{METHODS[c].hint}</span>
          </button>
        ))}
      </div>

      {!plans && !error && <div className="h-40 animate-pulse rounded-xl bg-slate-100" />}

      {plans && (
        <div className="grid gap-4 sm:grid-cols-2">
          {plans.plans.map((plan) => {
            const price = plan.prices[currency];
            const yearly = plan.id === "yearly";
            const saving =
              yearly && monthly
                ? Math.round((1 - Number(price) / (Number(monthly.prices[currency]) * 12)) * 100)
                : 0;
            return (
              <div
                key={plan.id}
                className={`relative flex flex-col rounded-2xl p-5 ring-1 ${
                  yearly ? "bg-emerald-50/60 ring-2 ring-emerald-600" : "ring-slate-200"
                }`}
              >
                {yearly && saving > 0 && (
                  <span className="absolute -top-3 right-4 rounded-full bg-emerald-700 px-2.5 py-0.5 text-xs font-semibold text-white">
                    Save {saving}%
                  </span>
                )}
                <p className="text-sm font-semibold text-slate-900">{plan.name}</p>
                <p className="mt-2 text-3xl font-semibold tracking-tight text-slate-900">{money(price, currency)}</p>
                <p className="text-sm text-slate-500">for {plan.days} days</p>
                <ul className="mt-4 flex-1 space-y-1.5 text-sm text-slate-700">
                  {["Unlimited shipments", "Duties, taxes and permits", "PDF reports", "Live tracking"].map((f) => (
                    <li key={f} className="flex items-center gap-2">
                      <Icon.Check className="h-4 w-4 shrink-0 text-emerald-600" />
                      {f}
                    </li>
                  ))}
                </ul>
                <button
                  disabled={!plans.enabled || busy !== null}
                  onClick={() => pay(plan.id)}
                  className={`mt-5 inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-50 ${
                    yearly
                      ? "bg-emerald-700 text-white hover:bg-emerald-800"
                      : "text-slate-900 ring-1 ring-inset ring-slate-300 hover:bg-slate-50"
                  }`}
                >
                  {busy === plan.id && (
                    <span className="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent" />
                  )}
                  {busy === plan.id ? "Opening Chapa…" : `Pay ${money(price, currency)}`}
                </button>
              </div>
            );
          })}
        </div>
      )}

      {plans && !plans.enabled && (
        <p className="flex items-center gap-2 rounded-xl bg-slate-50 p-3 text-sm text-slate-600 ring-1 ring-inset ring-slate-200">
          <Icon.Info className="h-4 w-4 shrink-0" />
          Payments open very soon. Your trial keeps running until then.
        </p>
      )}
      {error && (
        <p className="flex items-center gap-2 rounded-xl bg-red-50 p-3 text-sm text-red-800 ring-1 ring-inset ring-red-200">
          <Icon.Alert className="h-4 w-4 shrink-0" />
          {error}
        </p>
      )}

      <p className="flex items-center gap-2 text-xs text-slate-500">
        <Icon.Shield className="h-4 w-4 shrink-0" />
        Payments are handled by Chapa. ClearPath never sees your card or mobile-money details.
      </p>
    </section>
  );
}
