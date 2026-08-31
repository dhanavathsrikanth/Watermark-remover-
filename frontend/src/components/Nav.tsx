"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { useTheme } from "@/lib/theme";
import { useAuth } from "@/lib/auth";

const links = [
  { href: "/", label: "Tool" },
  { href: "/guides", label: "Guides" },
  { href: "/pricing", label: "Pricing" },
  { href: "/about", label: "About" },
  { href: "/dashboard", label: "Analytics" },
  { href: "/developers", label: "API" },
  { href: "/org", label: "Team" },
];

export default function Nav() {
  const pathname = usePathname();
  const { theme, toggle } = useTheme();
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);

  return (
    <header className="border-b border-[var(--border)] bg-[var(--card)]/90 backdrop-blur sticky top-0 z-30">
      <div className="max-w-5xl mx-auto px-4 h-14 flex items-center justify-between gap-4">
        <Link href="/" className="text-lg font-semibold tracking-tight shrink-0">
          Sans<span className="text-[var(--accent)]">Trace</span>
        </Link>

        {/* Desktop nav */}
        <nav className="hidden md:flex items-center gap-1">
          {links.map((l) => (
            <Link
              key={l.href}
              href={l.href}
              className={`px-3 py-1.5 rounded-lg text-sm transition ${
                pathname === l.href
                  ? "bg-[var(--accent-soft)] text-[var(--accent)] font-medium"
                  : "text-[var(--muted)] hover:text-[var(--ink)]"
              }`}
            >
              {l.label}
            </Link>
          ))}
        </nav>

        <div className="flex items-center gap-2">
          <button
            onClick={toggle}
            className="p-2 rounded-lg text-[var(--muted)] hover:bg-[var(--accent-soft)] transition"
            aria-label="Toggle dark mode"
          >
            {theme === "dark" ? "☀️" : "🌙"}
          </button>

          {user ? (
            <div className="hidden sm:flex items-center gap-2">
              <Link
                href="/account"
                className="text-sm text-[var(--muted)] hover:text-[var(--ink)]"
              >
                {user.name || user.email}
                {user.plan === "pro" && (
                  <span className="ml-1 text-[10px] uppercase bg-[var(--accent)] text-white px-1.5 py-0.5 rounded">
                    Pro
                  </span>
                )}
              </Link>
              <Link
                href="/history"
                className="text-sm text-[var(--muted)] hover:text-[var(--ink)]"
              >
                History
              </Link>
              <button
                onClick={logout}
                className="text-xs text-[var(--muted)] hover:text-[var(--ink)]"
              >
                Log out
              </button>
            </div>
          ) : (
            <Link
              href="/login"
              className="hidden sm:inline-flex text-sm px-3 py-1.5 rounded-lg bg-[var(--accent)] text-white font-medium hover:opacity-90"
            >
              Sign in
            </Link>
          )}

          {/* Mobile menu button */}
          <button
            className="md:hidden p-2 text-[var(--muted)]"
            onClick={() => setOpen(!open)}
            aria-label="Menu"
          >
            {open ? "✕" : "☰"}
          </button>
        </div>
      </div>

      {/* Mobile drawer */}
      {open && (
        <div className="md:hidden border-t border-[var(--border)] bg-[var(--card)] px-4 py-3 space-y-1 safe-bottom">
          {links.map((l) => (
            <Link
              key={l.href}
              href={l.href}
              onClick={() => setOpen(false)}
              className={`block px-3 py-2.5 rounded-lg text-sm ${
                pathname === l.href
                  ? "bg-[var(--accent-soft)] text-[var(--accent)] font-medium"
                  : "text-[var(--ink)]"
              }`}
            >
              {l.label}
            </Link>
          ))}
          <hr className="border-[var(--border)] my-2" />
          {user ? (
            <>
              <Link href="/account" onClick={() => setOpen(false)} className="block px-3 py-2.5 text-sm">
                Account {user.plan === "pro" && "(Pro)"}
              </Link>
              <Link href="/history" onClick={() => setOpen(false)} className="block px-3 py-2.5 text-sm">
                History
              </Link>
              <button
                onClick={() => {
                  logout();
                  setOpen(false);
                }}
                className="block w-full text-left px-3 py-2.5 text-sm text-[var(--muted)]"
              >
                Log out
              </button>
            </>
          ) : (
            <Link
              href="/login"
              onClick={() => setOpen(false)}
              className="block px-3 py-2.5 rounded-lg text-sm bg-[var(--accent)] text-white text-center font-medium"
            >
              Sign in
            </Link>
          )}
        </div>
      )}
    </header>
  );
}
