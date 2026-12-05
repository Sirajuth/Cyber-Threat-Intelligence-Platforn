"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const NAV_ITEMS = [
  { href: "/", label: "Dashboard" },
  { href: "/feed", label: "Intelligence Feed" },
  { href: "/sources", label: "Sources" },
  { href: "/vulnerabilities", label: "Vulnerabilities" },
  { href: "/advisories", label: "Security Advisories" },
  { href: "/research", label: "Research Workspace" },
  { href: "/reports", label: "Reports" },
  { href: "/templates", label: "Report Templates" },
  { href: "/jobs", label: "Jobs and Activity" },
  { href: "/classification", label: "Classification Review" },
  { href: "/entities", label: "Entity Explorer" },
  { href: "/indicators", label: "Indicators" },
  { href: "/research-review", label: "Research Review" },
  { href: "/ai-config", label: "AI Configuration" },
  { href: "/settings", label: "Settings" },
];

export function Sidebar() {
  const pathname = usePathname();

  return (
    <aside className="fixed inset-y-0 left-0 z-40 hidden w-64 flex-col border-r border-surface-200 bg-white lg:flex">
      <div className="flex h-16 items-center gap-2 border-b border-surface-200 px-6">
        <span className="text-lg font-semibold tracking-tight">CTI Platform</span>
      </div>
      <nav className="flex-1 space-y-1 p-3">
        {NAV_ITEMS.map((item) => {
          const active =
            item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`block rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                active
                  ? "bg-surface-900 text-white"
                  : "text-surface-700 hover:bg-surface-100"
              }`}
            >
              {item.label}
            </Link>
          );
        })}
      </nav>
      <div className="border-t border-surface-200 p-4 text-xs text-surface-700">
        v0.1.0 · Foundation
      </div>
    </aside>
  );
}
