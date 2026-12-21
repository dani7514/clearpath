import Link from "next/link";

import { Icon } from "@/components/ui";

/** Shown on account pages to someone signed out. */
export default function SignInNeeded({ next, text }: { next: string; text: string }) {
  return (
    <div className="mx-auto w-full max-w-md px-4 py-16 text-center">
      <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-slate-100 text-slate-500">
        <Icon.Shield className="h-6 w-6" />
      </span>
      <p className="mt-4 text-slate-700">{text}</p>
      <div className="mt-6 flex justify-center gap-3">
        <Link
          href={`/signin?next=${encodeURIComponent(next)}`}
          className="rounded-xl bg-emerald-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800"
        >
          Sign in
        </Link>
        <Link
          href={`/signup?next=${encodeURIComponent(next)}`}
          className="rounded-xl px-4 py-2.5 text-sm font-semibold text-slate-900 ring-1 ring-inset ring-slate-300 hover:bg-slate-50"
        >
          Create an account
        </Link>
      </div>
    </div>
  );
}
