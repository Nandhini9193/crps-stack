"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  IconShield, IconHome, IconTarget, IconMoney, IconTruck, IconBulb, IconUsers,
} from "./icons";

type Item = { href: string; label: string; icon: (p: { className?: string }) => JSX.Element };

const GROUPS: Array<{ title: string; items: Item[] }> = [
  {
    title: "Overview",
    items: [
      { href: "/", label: "Dashboard", icon: IconHome },
      { href: "/customers", label: "Who might leave", icon: IconTarget },
      { href: "/best-customers", label: "Best customers", icon: IconUsers },
      { href: "/revenue", label: "Money at risk", icon: IconMoney },
    ],
  },
  {
    title: "Find the cause",
    items: [
      { href: "/suppliers", label: "Supplier impact", icon: IconTruck },
      { href: "/actions", label: "What to do", icon: IconBulb },
    ],
  },
];

/** A route is active on an exact match, or when it is the parent of a detail page. */
function isActive(pathname: string, href: string) {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);
}

export function Sidebar() {
  const pathname = usePathname() ?? "/";

  return (
    <aside className="lg:fixed lg:inset-y-0 lg:left-0 lg:w-[264px] lg:border-r lg:border-line
                      bg-surface border-b border-line lg:border-b-0 z-40">
      <Link href="/" className="flex items-center gap-3 px-5 h-[72px] lg:border-b lg:border-line">
        <span className="w-9 h-9 rounded-[10px] grid place-items-center text-white shrink-0
                         bg-gradient-to-br from-[#3B63E8] to-[#1E3FB8] shadow-sm">
          <IconShield />
        </span>
        <span className="leading-tight">
          <span className="block font-display font-extrabold text-[16px] tracking-tight">CRPS</span>
          <span className="block text-[11px] text-ink3">Customer Revenue Protection</span>
        </span>
      </Link>

      <nav className="px-3 py-4 flex gap-6 lg:block overflow-x-auto">
        {GROUPS.map((g) => (
          <div key={g.title} className="lg:mb-6 shrink-0">
            <div className="hidden lg:block px-3 pb-2 font-mono text-[10px] uppercase
                            tracking-[0.14em] text-ink3 font-semibold">
              {g.title}
            </div>
            <ul className="flex lg:block gap-1">
              {g.items.map((it) => {
                const active = isActive(pathname, it.href);
                return (
                  <li key={it.href}>
                    <Link
                      href={it.href}
                      aria-current={active ? "page" : undefined}
                      className={`flex items-center gap-3 px-3 py-2.5 rounded-ctl whitespace-nowrap
                                  font-display text-[14px] font-bold transition-colors
                                  ${active
                                    ? "bg-accentBg text-accentInk ring-1 ring-inset ring-accent/25"
                                    : "text-ink2 hover:text-ink hover:bg-surface2"}`}
                    >
                      <it.icon className={active ? "text-accent" : "text-ink3"} />
                      {it.label}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </nav>
    </aside>
  );
}
