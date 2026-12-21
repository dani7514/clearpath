"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

import InstallApp from "@/components/InstallApp";
import ThemeToggle from "@/components/ThemeToggle";
import { useAccount } from "@/lib/account";
import { cx, Icon } from "@/components/ui";

/** Sent when the user asks for a new shipment, so the shipment page can start again even if it is already open. */
export const NEW_SHIPMENT_EVENT = "clearpath:new-shipment";

interface NavLink {
  href: string;
  label: string;
  menuLabel: string;
  detail: string;
  newShipment?: boolean;
}

const LINKS: NavLink[] = [
  { href: "/shipment", label: "Shipment", menuLabel: "New shipment", detail: "Upload an invoice or type in goods", newShipment: true },
  { href: "/track", label: "Track shipment", menuLabel: "Track shipment", detail: "Follow an air waybill or container number" },
  { href: "/tariff", label: "Tariff lookup", menuLabel: "Tariff lookup", detail: "Search the tariff by code or product" },
];

export default function Header() {
  const pathname = usePathname();
  const [menu, setMenu] = useState(false);
  const account = useAccount();
  const user = account.status === "signed-in" ? account.user : null;
  const initial = user ? (user.name || user.email).slice(0, 1).toUpperCase() : "";

  useEffect(() => {
    if (!menu) return;
    const close = (event: KeyboardEvent) => event.key === "Escape" && setMenu(false);
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [menu]);

  function follow(link: NavLink) {
    setMenu(false);
    if (link.newShipment) window.dispatchEvent(new Event(NEW_SHIPMENT_EVENT));
  }

  return (
    // A backdrop filter would trap the menu's full-screen overlay inside the header: drop it while the menu is open.
    <header
      className={cx(
        "sticky top-0 z-30 border-b border-slate-200 pt-[env(safe-area-inset-top)]",
        menu ? "bg-white" : "bg-white/95 backdrop-blur",
      )}
    >
      <div className="mx-auto flex h-14 max-w-7xl items-center gap-6 px-4 sm:px-6">
        <Link href="/" onClick={() => setMenu(false)} className="flex items-center gap-2 font-semibold text-slate-900">
          <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-emerald-700 text-white">
            <Icon.Logo className="h-4 w-4" />
          </span>
          ClearPath
        </Link>
        <nav className="hidden items-center gap-1 text-sm sm:flex">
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
          {user ? (
            <Link
              href="/account"
              title={`${user.email}: your account`}
              className="flex items-center gap-2 rounded-full py-1 pl-1 pr-1 text-sm font-medium text-slate-700 hover:bg-slate-100 sm:pr-3"
            >
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-emerald-700 text-sm font-semibold text-white">
                {initial}
              </span>
              <span className="hidden sm:inline">
                {user.plan === "trial" ? `Trial · ${user.days_left} days` : user.plan === "paid" ? "Account" : "Trial ended"}
              </span>
            </Link>
          ) : account.status === "signed-out" ? (
            <>
              <Link
                href="/signin"
                className="hidden rounded-lg px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100 sm:block"
              >
                Sign in
              </Link>
              <Link
                href="/signup"
                className="rounded-lg bg-emerald-700 px-3 py-2 text-sm font-medium text-white hover:bg-emerald-800"
              >
                <span className="sm:hidden">Sign up</span>
                <span className="hidden sm:inline">Start free trial</span>
              </Link>
            </>
          ) : null}
          <span className="hidden sm:block">
            <ThemeToggle />
          </span>
          <span className="hidden sm:block">
            <InstallApp />
          </span>
          <button
            type="button"
            onClick={() => setMenu(!menu)}
            aria-expanded={menu}
            aria-controls="app-menu"
            aria-label={menu ? "Close the menu" : "Open the menu"}
            className="-mr-2 flex h-10 w-10 items-center justify-center rounded-lg text-slate-700 hover:bg-slate-100 sm:hidden"
          >
            {menu ? <Icon.Close className="h-6 w-6" /> : <Icon.Menu className="h-6 w-6" />}
          </button>
        </div>
      </div>

      {menu && (
        <>
          <button
            type="button"
            aria-label="Close the menu"
            onClick={() => setMenu(false)}
            className="fixed inset-0 top-[calc(3.5rem+env(safe-area-inset-top))] z-20 bg-black/40 sm:hidden"
          />
          <nav
            id="app-menu"
            className="absolute inset-x-0 top-full z-30 border-b border-slate-200 bg-white px-4 pb-5 pt-2 shadow-lg sm:hidden"
          >
            <ul className="space-y-1">
              {[
                ...LINKS,
                ...(user
                  ? [
                      { href: "/shipments", label: "", menuLabel: "My shipments", detail: "Shipments you saved" },
                      { href: "/account", label: "", menuLabel: "Account", detail: `${user.email}` },
                    ]
                  : [{ href: "/signin", label: "", menuLabel: "Sign in", detail: "Or create an account: free trial" }]),
              ].map((link) => (
                <li key={link.href}>
                  <Link
                    href={link.href}
                    onClick={() => follow(link)}
                    className={cx(
                      "block rounded-xl px-3 py-3",
                      pathname === link.href ? "bg-emerald-50" : "hover:bg-slate-50",
                    )}
                  >
                    <span className="block font-medium text-slate-900">{link.menuLabel}</span>
                    <span className="block text-sm text-slate-500">{link.detail}</span>
                  </Link>
                </li>
              ))}
            </ul>
            <div className="mt-3 flex items-center justify-between gap-3 border-t border-slate-100 px-3 pt-4">
              <ThemeToggle withLabel />
              <InstallApp />
            </div>
          </nav>
        </>
      )}
    </header>
  );
}
