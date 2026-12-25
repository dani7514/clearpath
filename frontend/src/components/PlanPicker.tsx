"use client";

import { useEffect, useState } from "react";

import { Icon } from "@/components/ui";
import { updateUser } from "@/lib/account";
import {
  getPayment,
  getPlans,
  payByTelebirr,
  startCheckout,
  type PayCurrency,
  type Payment,
  type PlanId,
  type Plans,
  type TelebirrPayment,
  type User,
} from "@/lib/api";

type Method = "telebirr" | "ETB" | "USD";

const METHODS: Record<Method, { label: string; hint: string }> = {
  telebirr: { label: "Telebirr", hint: "Send money from your Telebirr app" },
  ETB: { label: "Birr through Chapa", hint: "CBE Birr, M-Pesa, Ethiopian bank cards" },
  USD: { label: "International card", hint: "Visa, Mastercard, in US dollars" },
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
            payment &&
            (payment.plan.startsWith("pack")
              ? `You now have ${payment.user.credits ?? 0} shipment credits.`
              : payment.user.paid_until && `Your ${payment.plan} plan runs until ${day(payment.user.paid_until)}.`)}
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

/** Step-by-step Telebirr transfer: send the price, then type the transaction number from the SMS. */
function TelebirrSteps({
  plan,
  price,
  to,
  onCancel,
}: {
  plan: { id: PlanId; name: string; kind: "credits" | "plan" };
  price: string;
  to: { number: string; name: string | null };
  onCancel: () => void;
}) {
  const [receipt, setReceipt] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<TelebirrPayment | null>(null);
  const [copied, setCopied] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const done = await payByTelebirr(plan.id, receipt);
      setResult(done);
      if (done.user) updateUser(done.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "The payment could not be checked");
    } finally {
      setBusy(false);
    }
  }

  if (result) {
    const ok = result.status === "paid";
    return (
      <div
        className={`flex items-start gap-3 rounded-xl p-4 text-sm ring-1 ring-inset ${
          ok ? "bg-emerald-50 text-emerald-900 ring-emerald-200" : "bg-sky-50 text-sky-900 ring-sky-200"
        }`}
      >
        {ok ? <Icon.Check className="mt-0.5 h-5 w-5 shrink-0" /> : <Icon.Info className="mt-0.5 h-5 w-5 shrink-0" />}
        <div className="min-w-0 flex-1">
          <p className="font-semibold">{ok ? "Payment confirmed. Thank you!" : "Payment received, waiting for a check"}</p>
          <p className="mt-0.5">
            {ok
              ? plan.kind === "credits"
                ? `You now have ${result.user?.credits ?? 0} shipment credit${result.user?.credits === 1 ? "" : "s"}.`
                : result.user?.paid_until && `Your ${result.plan} plan runs until ${day(result.user.paid_until)}.`
              : `We couldn't confirm transaction ${result.receipt_no} automatically, so we'll check it by hand, usually within a day. You get what you paid for as soon as it's confirmed.`}
          </p>
        </div>
        <button onClick={onCancel} className="shrink-0 rounded-lg p-1 opacity-70 hover:opacity-100" aria-label="Close">
          <Icon.Close className="h-4 w-4" />
        </button>
      </div>
    );
  }

  return (
    <div className="rounded-2xl bg-slate-50 p-5 ring-1 ring-inset ring-slate-200">
      <div className="flex items-start justify-between gap-3">
        <p className="font-semibold text-slate-900">
          {plan.kind === "credits" ? `Buy ${plan.name} with Telebirr` : `Pay the ${plan.name.toLowerCase()} plan with Telebirr`}
        </p>
        <button onClick={onCancel} className="rounded-lg p-1 text-slate-500 hover:text-slate-900" aria-label="Cancel">
          <Icon.Close className="h-4 w-4" />
        </button>
      </div>
      <ol className="mt-4 space-y-4 text-sm text-slate-700">
        <li className="flex gap-3">
          <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-emerald-700 text-xs font-semibold text-white">
            1
          </span>
          <div className="min-w-0">
            <p>
              In the Telebirr app (or <span className="font-mono">*127#</span>), send exactly{" "}
              <span className="font-semibold text-slate-900">{money(price, "ETB")}</span> to:
            </p>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <span className="rounded-lg bg-white px-3 py-1.5 font-mono text-base font-semibold tracking-wide text-slate-900 ring-1 ring-slate-200">
                {to.number}
              </span>
              <button
                type="button"
                onClick={() => {
                  void navigator.clipboard?.writeText(to.number);
                  setCopied(true);
                }}
                className="rounded-lg px-2.5 py-1.5 text-xs font-medium text-emerald-700 ring-1 ring-inset ring-emerald-200 hover:bg-emerald-50"
              >
                {copied ? "Copied" : "Copy"}
              </button>
            </div>
            {to.name && <p className="mt-1 text-xs text-slate-500">Name shown in Telebirr: {to.name}</p>}
          </div>
        </li>
        <li className="flex gap-3">
          <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-emerald-700 text-xs font-semibold text-white">
            2
          </span>
          <form onSubmit={submit} className="min-w-0 flex-1">
            <label htmlFor="receipt" className="block">
              Type the transaction number from the Telebirr SMS:
            </label>
            <div className="mt-2 flex flex-col gap-2 sm:flex-row">
              <input
                id="receipt"
                value={receipt}
                onChange={(e) => setReceipt(e.target.value.toUpperCase())}
                placeholder="e.g. CHQ0FJ403O"
                autoComplete="off"
                spellCheck={false}
                className="min-w-0 flex-1 rounded-xl bg-white px-3 py-2.5 font-mono uppercase tracking-wide text-slate-900 ring-1 ring-inset ring-slate-300 placeholder:normal-case placeholder:tracking-normal placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-emerald-600"
              />
              <button
                disabled={busy || receipt.trim().length < 8}
                className="inline-flex items-center justify-center gap-2 rounded-xl bg-emerald-700 px-4 py-2.5 font-semibold text-white hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {busy && <span className="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent" />}
                {busy ? "Checking…" : "Confirm payment"}
              </button>
            </div>
            <p className="mt-1.5 text-xs text-slate-500">
              It&apos;s in the SMS Telebirr sends after the transfer: &quot;Your transaction number is …&quot;.
            </p>
          </form>
        </li>
      </ol>
      {error && (
        <p className="mt-4 flex items-start gap-2 rounded-xl bg-red-50 p-3 text-sm text-red-800 ring-1 ring-inset ring-red-200">
          <Icon.Alert className="mt-0.5 h-4 w-4 shrink-0" />
          {error}
        </p>
      )}
    </div>
  );
}

export default function PlanPicker({ user }: { user: User }) {
  const [plans, setPlans] = useState<Plans | null>(null);
  const [method, setMethod] = useState<Method | null>(null);
  const [busy, setBusy] = useState<PlanId | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [txRef, setTxRef] = useState<string | null>(null);
  const [telebirrPlan, setTelebirrPlan] = useState<PlanId | null>(null);

  useEffect(() => {
    const ref = new URLSearchParams(window.location.search).get("payment");
    getPlans()
      .then((found) => {
        setPlans(found);
        setMethod(found.telebirr ? "telebirr" : found.enabled ? "ETB" : null);
      })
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
    if (method === "telebirr") {
      setTelebirrPlan(plan);
      return;
    }
    if (!method) return;
    setBusy(plan);
    setError(null);
    try {
      const { checkout_url } = await startCheckout(plan, method);
      window.location.assign(checkout_url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "The payment could not be started");
      setBusy(null);
    }
  }

  const methods: Method[] = plans ? [...(plans.telebirr ? ["telebirr" as const] : []), ...(plans.enabled ? ["ETB" as const, "USD" as const] : [])] : [];
  const currency: PayCurrency = method === "USD" ? "USD" : "ETB";
  const monthly = plans?.plans.find((p) => p.id === "monthly");
  const single = plans?.plans.find((p) => p.id === "pack1");
  const packs = plans?.plans.filter((p) => p.kind === "credits") ?? [];
  const periods = plans?.plans.filter((p) => p.kind === "plan") ?? [];
  const chosen = plans?.plans.find((p) => p.id === telebirrPlan);
  const extendsFrom =
    user.plan === "expired" ? "starting today" : user.plan === "trial" ? "after your trial" : "after your current plan";

  return (
    <section id="plans" className="space-y-5 rounded-2xl bg-white p-6 shadow-sm ring-1 ring-slate-200">
      {txRef && <PaymentResult txRef={txRef} onDone={closeResult} />}

      <div>
        <h2 className="font-semibold text-slate-900">{user.plan === "paid" ? "Add more" : "Buy credits or a plan"}</h2>
        <p className="mt-1 text-sm text-slate-600">
          Pay once, no automatic renewal. Plan time is added {extendsFrom}, so you never lose days.
        </p>
      </div>

      {methods.length > 1 && (
        <div className={`grid gap-2 rounded-xl bg-slate-100 p-1 ${methods.length === 3 ? "sm:grid-cols-3" : "grid-cols-2"}`} role="radiogroup" aria-label="Pay with">
          {methods.map((m) => (
            <button
              key={m}
              role="radio"
              aria-checked={method === m}
              onClick={() => {
                setMethod(m);
                setTelebirrPlan(null);
              }}
              className={`rounded-lg px-3 py-2 text-left transition ${
                method === m ? "bg-white shadow-sm ring-1 ring-slate-200" : "hover:bg-white/60"
              }`}
            >
              <span className="block text-sm font-semibold text-slate-900">{METHODS[m].label}</span>
              <span className="block text-xs text-slate-500">{METHODS[m].hint}</span>
            </button>
          ))}
        </div>
      )}

      {!plans && !error && <div className="h-40 animate-pulse rounded-xl bg-slate-100" />}

      {plans && chosen && method === "telebirr" && plans.telebirr && (
        <TelebirrSteps
          plan={chosen}
          price={chosen.prices.ETB}
          to={plans.telebirr}
          onCancel={() => setTelebirrPlan(null)}
        />
      )}

      {plans && !(chosen && method === "telebirr") && (
        <>
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Pay per shipment</h3>
            <p className="text-sm text-slate-500">
              For a few shipments a year. One credit opens one shipment; credits don&apos;t expire.
            </p>
            <div className="mt-3 grid gap-3 sm:grid-cols-3">
              {packs.map((pack) => {
                const price = pack.prices[currency];
                const n = pack.credits ?? 1;
                const each = Number(price) / n;
                const saving = single ? Math.round((1 - each / Number(single.prices[currency])) * 100) : 0;
                return (
                  <div key={pack.id} className="relative flex flex-col rounded-2xl p-4 ring-1 ring-slate-200">
                    {saving > 0 && (
                      <span className="absolute -top-2.5 right-3 rounded-full bg-emerald-700 px-2 py-0.5 text-xs font-semibold text-white">
                        Save {saving}%
                      </span>
                    )}
                    <p className="text-sm font-semibold text-slate-900">{pack.name}</p>
                    <p className="mt-1 text-2xl font-semibold tracking-tight text-slate-900">{money(price, currency)}</p>
                    <p className="text-xs text-slate-500">
                      {n > 1 ? `${money(String(Math.round(each * 100) / 100), currency)} each` : "one shipment"}
                    </p>
                    <button
                      disabled={!method || busy !== null}
                      onClick={() => pay(pack.id)}
                      className="mt-3 inline-flex items-center justify-center gap-2 rounded-xl px-3 py-2 text-sm font-semibold text-slate-900 ring-1 ring-inset ring-slate-300 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      {busy === pack.id && (
                        <span className="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent" />
                      )}
                      {busy === pack.id ? "Opening Chapa…" : "Buy"}
                    </button>
                  </div>
                );
              })}
            </div>
          </div>

          <div>
            <h3 className="text-sm font-semibold text-slate-900">Plans</h3>
            <p className="text-sm text-slate-500">For agents and regular importers: unlimited shipments.</p>
            <div className="mt-3 grid gap-4 sm:grid-cols-2">
              {periods.map((plan) => {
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
                      disabled={!method || busy !== null}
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
                      {busy === plan.id
                        ? "Opening Chapa…"
                        : method === "telebirr"
                          ? `Pay ${money(price, currency)} with Telebirr`
                          : `Pay ${money(price, currency)}`}
                    </button>
                  </div>
                );
              })}
            </div>
          </div>
        </>
      )}

      {plans && methods.length === 0 && (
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
        {method === "telebirr"
          ? "Each transaction number can be used once. ClearPath checks it on Ethio Telecom's official receipt."
          : "Card payments are handled by Chapa. ClearPath never sees your card or mobile-money details."}
      </p>
    </section>
  );
}
