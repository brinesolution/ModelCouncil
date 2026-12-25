"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { ThemeSwitch } from "@/components/theme-switch";

const PAGES = [
  { href: "/simulate", label: "Simulate", also: "/simulations/full-live" },
  { href: "/runs", label: "Runs", also: "/simulations/result" },
];

export function SiteHeader() {
  const path = usePathname();
  return (
    <header className="siteHeader">
      <div className="siteHeaderInner">
        <Link className="brand" href="/" aria-label="ModelCouncil home">
          <i aria-hidden="true" />ModelCouncil
        </Link>
        <nav className="siteNav" aria-label="Main">
          {PAGES.map((page) => (
            <Link
              key={page.href}
              href={page.href}
              aria-current={path.startsWith(page.href) || path.startsWith(page.also) ? "page" : undefined}
            >
              {page.label}
            </Link>
          ))}
        </nav>
        <ThemeSwitch />
      </div>
    </header>
  );
}
