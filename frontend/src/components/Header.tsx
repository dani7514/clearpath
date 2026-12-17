"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import InstallApp from "@/components/InstallApp";
import { cx, Icon } from "@/components/ui";

const LINKS = [
  { href: "/", label: "Shipment" },
  { href: "/tariff", label: "Tariff lookup" },
];

export default function Header() {
  const pathname = usePathname();
  return (
    <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-7xl items-center gap-3 px-4 sm:gap-6 sm:px-6">
        <Link href="/" className="flex items-center gap-2 font-semibold text-slate-900">
          <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-emerald-700 text-white">
            <Icon.Logo className="h-4 w-4" />
          </span>
          ClearPath
        </Link>
        <nav className="flex items-center gap-1 text-sm">
          {LINKS.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              className={cx(
                "rounded-md px-2.5 py-1.5 font-medium transition-colors",
                pathname === link.href ? "bg-slate-100 text-slate-900" : "text-slate-500 hover:text-slate-900",
              )}
            >
              {link.label}
            </Link>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-3">
          <span className="hidden text-xs text-slate-500 md:block">
            Import assistant · estimates, not official assessments
          </span>
          <InstallApp />
        </div>
      </div>
    </header>
  );
}
