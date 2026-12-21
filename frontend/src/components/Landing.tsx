import Link from "next/link";
import type { ReactNode } from "react";

import { cx, Icon } from "@/components/ui";

const primary =
  "inline-flex items-center justify-center gap-2 rounded-xl bg-emerald-700 px-5 py-3 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-emerald-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-600";
const secondary =
  "inline-flex items-center justify-center gap-2 rounded-xl bg-white px-5 py-3 text-sm font-semibold text-slate-900 shadow-sm ring-1 ring-inset ring-slate-300 transition-colors hover:bg-slate-50";

const STEPS = [
  {
    icon: Icon.Upload,
    title: "Add your goods",
    text: "Upload the commercial or proforma invoice, or type the goods in. ClearPath reads every line: description, quantity, value, origin and Incoterm.",
  },
  {
    icon: Icon.Search,
    title: "Get the HS codes",
    text: "Each line is matched to a code in the official tariff, with the reason and the confidence. Confirm it or pick another in one tap.",
  },
  {
    icon: Icon.Doc,
    title: "See the cost and the paperwork",
    text: "Duty and every tax line by line, the permits the agencies ask for, and each step from the supplier to the release of your goods.",
  },
];

const FEATURES = [
  {
    icon: Icon.Sparkles,
    title: "Invoice reading",
    text: "PDF or photo, in any layout. Totals are checked and anything odd on the invoice is pointed out.",
  },
  {
    icon: Icon.Search,
    title: "HS codes you can check",
    text: "Suggested from all 7,667 lines of the Ethiopian tariff, with the reasoning shown, never a black box.",
  },
  {
    icon: Icon.File,
    title: "Duties and taxes",
    text: "Customs duty, excise, VAT, surtax, the social welfare levy and withholding in birr, at the official exchange rate.",
  },
  {
    icon: Icon.Shield,
    title: "Permits and documents",
    text: "Which agency permits your goods need, what your bank asks for and what goes with the declaration.",
  },
  {
    icon: Icon.Ship,
    title: "Shipment tracking",
    text: "Enter a container or air waybill number to see the route, the arrival date and each event, live.",
  },
  {
    icon: Icon.Download,
    title: "A report to share",
    text: "Download the whole estimate as a PDF for your manager, your bank or your customs agent.",
  },
];

const AUDIENCE = [
  {
    title: "Importers",
    text: "Know the landed cost before you pay the supplier, and which permits to apply for in time.",
  },
  {
    title: "Customs agents",
    text: "Turn a client's invoice into coded lines and a tax estimate in minutes, then check and adjust.",
  },
  {
    title: "Freight forwarders",
    text: "Quote clearance costs with the freight, and keep clients up to date on where their cargo is.",
  },
];

const FAQ = [
  {
    q: "Is the estimate what customs will charge?",
    a: "It is an estimate from the official rates, line by line, so you can plan and budget. The HS codes must be confirmed by a licensed customs agent, and the customs authority makes the final assessment.",
  },
  {
    q: "Which countries does it cover?",
    a: "Ethiopia in full: tariff, all taxes, permits and the clearance process. For 248 other countries and territories ClearPath reads the invoice and estimates customs duty and import VAT where the rates are published.",
  },
  {
    q: "What happens to my invoice?",
    a: "In the public demo, only the fictional sample invoices are read by the AI, so no business data is sent to it. To try your own goods, type them in: no AI is used for that.",
  },
  {
    q: "Does it cost anything?",
    a: "Trying ClearPath needs no account. Create one to save your shipments: it is free for 14 days. Paid plans, in birr through Chapa or by international card, are coming.",
  },
];

function Section({ id, eyebrow, title, intro, children, className }: {
  id?: string;
  eyebrow: string;
  title: string;
  intro?: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section id={id} className={cx("px-4 py-16 sm:px-6 sm:py-24", className)}>
      <div className="mx-auto max-w-6xl">
        <div className="mx-auto max-w-2xl text-center">
          <p className="text-sm font-semibold uppercase tracking-wider text-emerald-700">{eyebrow}</p>
          <h2 className="mt-2 text-3xl font-semibold tracking-tight text-slate-900 sm:text-4xl">{title}</h2>
          {intro && <p className="mt-4 text-base text-slate-600 sm:text-lg">{intro}</p>}
        </div>
        <div className="mt-12">{children}</div>
      </div>
    </section>
  );
}

/** A picture of the result, built from the Electronics sample invoice: what the user gets at the end. */
function ExampleEstimate() {
  const lines = [
    { name: "Smartphones", code: "8517.13.90", total: "286,922" },
    { name: "Phone cases", code: "3926.90.90", total: "43,996" },
    { name: "Power banks", code: "8507.60.30", total: "71,494" },
    { name: "Solar panels", code: "8541.43.00", total: "39,724" },
  ];
  return (
    <div className="relative">
      <div className="absolute -inset-4 -z-10 rounded-[2rem] bg-gradient-to-br from-emerald-200/60 via-sky-100/60 to-transparent blur-2xl" />
      <div className="overflow-hidden rounded-2xl bg-white shadow-xl ring-1 ring-slate-200">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3.5">
          <span className="flex items-center gap-2 text-sm font-medium text-slate-900">
            <Icon.File className="h-4 w-4 text-slate-400" />
            sample-invoice-electronics.pdf
          </span>
          <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-800">Example</span>
        </div>
        <ul className="divide-y divide-slate-100 px-5">
          {lines.map((line) => (
            <li key={line.code} className="flex items-center justify-between gap-3 py-3 text-sm">
              <span className="min-w-0">
                <span className="block truncate text-slate-900">{line.name}</span>
                <span className="font-mono text-xs text-slate-500">{line.code}</span>
              </span>
              <span className="flex items-center gap-2">
                <span className="tabular-nums text-slate-700">{line.total}</span>
                <Icon.Check className="h-4 w-4 text-emerald-600" />
              </span>
            </li>
          ))}
        </ul>
        <div className="bg-emerald-50 px-5 py-4">
          <p className="text-xs font-medium text-emerald-800">Total to pay at customs</p>
          <p className="mt-0.5 text-3xl font-semibold tabular-nums text-emerald-900">
            442,136 <span className="text-base font-medium text-emerald-700">ETB</span>
          </p>
          <p className="mt-1 text-xs text-emerald-800/80">40% of the customs value · 6,810 USD invoice, FOB</p>
        </div>
        <div className="grid grid-cols-3 divide-x divide-slate-100 border-t border-slate-100 text-center text-xs">
          <span className="px-2 py-3 text-slate-600">
            <span className="block text-base font-semibold text-slate-900">2</span>permits
          </span>
          <span className="px-2 py-3 text-slate-600">
            <span className="block text-base font-semibold text-slate-900">11</span>steps
          </span>
          <span className="px-2 py-3 text-slate-600">
            <span className="block text-base font-semibold text-slate-900">PDF</span>report
          </span>
        </div>
      </div>
    </div>
  );
}

export default function Landing() {
  return (
    <div className="bg-white">
      {/* hero */}
      <section className="relative overflow-hidden px-4 pb-16 pt-12 sm:px-6 sm:pb-24 sm:pt-20">
        <div className="absolute inset-0 -z-10 bg-gradient-to-b from-emerald-50/80 via-white to-white" />
        <div className="mx-auto grid max-w-6xl items-center gap-12 lg:grid-cols-[1.1fr_1fr]">
          <div className="text-center lg:text-left">
            <p className="inline-flex items-center gap-2 rounded-full bg-white px-3 py-1 text-xs font-medium text-emerald-800 shadow-sm ring-1 ring-emerald-200">
              <Icon.Sparkles className="h-3.5 w-3.5" />
              Customs and import assistant
            </p>
            <h1 className="mt-5 text-4xl font-semibold tracking-tight text-slate-900 sm:text-5xl lg:text-6xl">
              Know what your import will cost <span className="text-emerald-700">before it ships</span>
            </h1>
            <p className="mx-auto mt-5 max-w-xl text-base text-slate-600 sm:text-lg lg:mx-0">
              From a commercial invoice to HS codes, duties and taxes, permits and tracking, in minutes. Built for
              Ethiopian imports, with duty estimates for 248 other countries and territories.
            </p>
            <div className="mt-8 flex flex-col justify-center gap-3 sm:flex-row lg:justify-start">
              <Link href="/shipment" className={primary}>
                Start a shipment
                <Icon.Chevron className="h-4 w-4 -rotate-90" />
              </Link>
              <Link href="/track" className={secondary}>
                <Icon.Ship className="h-4 w-4" />
                Track a shipment
              </Link>
            </div>
            <p className="mt-4 text-xs text-slate-500">Free to try · no account needed · works on your phone</p>
          </div>
          <ExampleEstimate />
        </div>
      </section>

      {/* facts */}
      <section className="border-y border-slate-100 bg-slate-50 px-4 py-8 sm:px-6">
        <dl className="mx-auto grid max-w-6xl grid-cols-2 gap-6 text-center sm:grid-cols-4">
          {[
            ["7,667", "Ethiopian tariff lines"],
            ["6", "taxes and levies per line"],
            ["249", "countries and territories"],
            ["Live", "sea and air tracking"],
          ].map(([value, label]) => (
            <div key={label}>
              <dt className="text-2xl font-semibold text-slate-900 sm:text-3xl">{value}</dt>
              <dd className="mt-1 text-sm text-slate-600">{label}</dd>
            </div>
          ))}
        </dl>
      </section>

      <Section
        id="how"
        eyebrow="How it works"
        title="Three steps from invoice to estimate"
        intro="No forms to learn. ClearPath does the reading and the lookups; you check and confirm."
      >
        <ol className="grid gap-6 md:grid-cols-3">
          {STEPS.map(({ icon: StepIcon, title, text }, index) => (
            <li key={title} className="relative rounded-2xl bg-white p-6 shadow-sm ring-1 ring-slate-200">
              <span className="flex items-center gap-3">
                <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-emerald-700 text-white">
                  <StepIcon className="h-5 w-5" />
                </span>
                <span className="text-sm font-semibold text-emerald-700">Step {index + 1}</span>
              </span>
              <h3 className="mt-4 text-lg font-semibold text-slate-900">{title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-600">{text}</p>
            </li>
          ))}
        </ol>
      </Section>

      <Section
        eyebrow="Everything in one place"
        title="What ClearPath does for you"
        className="bg-slate-50"
      >
        <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map(({ icon: FeatureIcon, title, text }) => (
            <li key={title} className="rounded-2xl bg-white p-6 shadow-sm ring-1 ring-slate-200">
              <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-50 text-emerald-700">
                <FeatureIcon className="h-5 w-5" />
              </span>
              <h3 className="mt-4 font-semibold text-slate-900">{title}</h3>
              <p className="mt-1.5 text-sm leading-relaxed text-slate-600">{text}</p>
            </li>
          ))}
        </ul>
      </Section>

      <Section eyebrow="Who it is for" title="Made for the people who move goods">
        <ul className="grid gap-5 md:grid-cols-3">
          {AUDIENCE.map(({ title, text }) => (
            <li key={title} className="rounded-2xl border border-slate-200 p-6">
              <h3 className="text-lg font-semibold text-slate-900">{title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-600">{text}</p>
            </li>
          ))}
        </ul>
      </Section>

      {/* coming next */}
      <section className="px-4 sm:px-6">
        <div className="mx-auto max-w-6xl overflow-hidden rounded-3xl bg-slate-900 px-6 py-12 text-center sm:px-12 sm:py-16 dark:bg-slate-100 dark:ring-1 dark:ring-slate-200">
          <p className="text-sm font-semibold uppercase tracking-wider text-emerald-300 dark:text-emerald-600">Free for 14 days</p>
          <h2 className="mx-auto mt-2 max-w-2xl text-3xl font-semibold tracking-tight text-white sm:text-4xl dark:text-slate-950">
            Your own account, your shipments saved
          </h2>
          <p className="mx-auto mt-4 max-w-2xl text-slate-300 dark:text-slate-600">
            Create an account to keep every shipment and estimate in one place and open them again from any device. Paid
            plans, in birr or by international card, are coming.
          </p>
          <ul className="mx-auto mt-8 grid max-w-3xl gap-3 text-left text-sm text-slate-200 sm:grid-cols-3 dark:text-slate-700">
            {["Saved shipments and estimates", "Open them on any device", "Sign in with email or Google"].map((item) => (
              <li key={item} className="flex items-center gap-2 rounded-xl bg-white/5 px-4 py-3 ring-1 ring-white/10 dark:bg-slate-50 dark:ring-slate-200">
                <Icon.Check className="h-4 w-4 shrink-0 text-emerald-300 dark:text-emerald-600" />
                {item}
              </li>
            ))}
          </ul>
          <Link
            href="/signup"
            className="mt-8 inline-flex items-center justify-center gap-2 rounded-xl bg-emerald-500 px-5 py-3 text-sm font-semibold text-slate-950 hover:bg-emerald-400 dark:bg-emerald-700 dark:text-white"
          >
            Start your free trial
          </Link>
        </div>
      </section>

      <Section eyebrow="Questions" title="Good to know">
        <dl className="mx-auto max-w-3xl divide-y divide-slate-200 rounded-2xl ring-1 ring-slate-200">
          {FAQ.map(({ q, a }) => (
            <details key={q} className="group px-5 py-4 sm:px-6">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-4 font-medium text-slate-900">
                {q}
                <Icon.Chevron className="h-4 w-4 shrink-0 text-slate-400 transition group-open:rotate-180" />
              </summary>
              <p className="mt-3 text-sm leading-relaxed text-slate-600">{a}</p>
            </details>
          ))}
        </dl>
      </Section>

      {/* final call */}
      <section className="px-4 pb-16 sm:px-6 sm:pb-24">
        <div className="mx-auto max-w-6xl rounded-3xl bg-gradient-to-br from-emerald-700 to-emerald-900 px-6 py-12 text-center sm:py-16 dark:from-emerald-100 dark:to-emerald-50 dark:ring-1 dark:ring-emerald-200">
          <h2 className="text-3xl font-semibold tracking-tight text-white sm:text-4xl dark:text-slate-950">Try it with your next shipment</h2>
          <p className="mx-auto mt-3 max-w-xl text-emerald-100 dark:text-emerald-900">
            Start with a sample invoice or type in your goods. It takes a few minutes.
          </p>
          <div className="mt-8 flex flex-col justify-center gap-3 sm:flex-row">
            <Link
              href="/shipment"
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-white px-5 py-3 text-sm font-semibold text-emerald-800 shadow-sm hover:bg-emerald-50"
            >
              Start a shipment
            </Link>
            <Link
              href="/tariff"
              className="inline-flex items-center justify-center gap-2 rounded-xl px-5 py-3 text-sm font-semibold text-white ring-1 ring-inset ring-white/40 hover:bg-white/10 dark:text-slate-950 dark:ring-slate-400"
            >
              Look up a tariff code
            </Link>
          </div>
        </div>
      </section>
    </div>
  );
}
