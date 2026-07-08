"use client";

import Link from "next/link";
import type { ReactNode } from "react";

const NAV_LINKS = [
  { href: "/dashboard", label: "Dashboard", key: "dashboard" },
  { href: "/clients", label: "Clients", key: "clients" },
  { href: "/projects", label: "Projects", key: "projects" },
  { href: "/invoices", label: "Invoices", key: "invoices" },
  { href: "/analytics", label: "Analytics", key: "analytics" },
  { href: "/chat", label: "Ask", key: "chat" },
  { href: "/settings", label: "Settings", key: "settings" },
];

interface AppNavProps {
  active: string;
  right?: ReactNode;
}

export function AppNav({ active, right }: AppNavProps) {
  return (
    <nav style={styles.nav}>
      <span style={styles.wordmark}>Node-Agent</span>
      <div style={styles.navLinks}>
        {NAV_LINKS.map((link) => (
          <Link
            key={link.key}
            href={link.href}
            style={{ ...styles.navLink, ...(active === link.key ? styles.navLinkActive : {}) }}
          >
            {link.label}
          </Link>
        ))}
      </div>
      {right && <div style={styles.navRight}>{right}</div>}
    </nav>
  );
}

const styles: Record<string, React.CSSProperties> = {
  nav: {
    borderBottom: "1px solid #2a2a2a",
    background: "#141414",
    padding: "0 32px",
    height: 56,
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
  },
  wordmark: { fontFamily: "Georgia, serif", fontSize: 18, color: "#e8d5b0" },
  navLinks: { display: "flex", gap: 24 },
  navLink: { fontSize: 13, color: "#6b6659", textDecoration: "none" },
  navLinkActive: { color: "#e8d5b0" },
  navRight: { display: "flex", alignItems: "center", gap: 12 },
};
