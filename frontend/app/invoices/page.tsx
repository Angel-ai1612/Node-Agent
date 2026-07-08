"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { createClient } from "@/lib/supabase";
import { apiRequest } from "@/lib/api";

interface Invoice {
  id: string;
  invoice_number: string;
  status: string;
  total: number;
  due_date: string;
  pdf_url: string | null;
  created_at: string;
  clients: { name: string; company: string | null } | null;
}

export default function InvoicesPage() {
  const router = useRouter();
  const supabase = createClient();
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [token, setToken] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    supabase.auth.getSession().then(({ data: { session } }) => {
      if (!session) { router.push("/auth/login"); return; }
      setToken(session.access_token);
      apiRequest<Invoice[]>("/invoices/", { token: session.access_token })
        .then(setInvoices)
        .catch((err) => setError(err instanceof Error ? err.message : "Could not load invoices."))
        .finally(() => setLoading(false));
    });
  }, []);

  async function markSent(id: string) {
    try {
      await apiRequest(`/invoices/${id}/send`, { method: "POST", token });
      setInvoices(prev => prev.map(inv => inv.id === id ? { ...inv, status: "sent" } : inv));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update invoice.");
    }
  }

  return (
    <div style={s.page}>
      <nav style={s.nav}>
        <span style={s.wordmark}>Node-Agent</span>
        <div style={s.navLinks}>
          <a href="/dashboard" style={s.navLink}>Dashboard</a>
          <a href="/clients" style={s.navLink}>Clients</a>
          <a href="/projects" style={s.navLink}>Projects</a>
          <a href="/invoices" style={{ ...s.navLink, color: "#e8d5b0" }}>Invoices</a>
        </div>
      </nav>

      <main style={s.main}>
        <h1 style={s.h1}>Invoices</h1>

        {error ? <div style={s.errorBox}>{error}</div> : loading ? <p style={s.muted}>Loading…</p> : invoices.length === 0 ? (
          <p style={s.muted}>No invoices yet. Run the agent on a document to generate one.</p>
        ) : (
          <div style={s.table}>
            <div style={s.tableHeader}>
              <span>Invoice</span><span>Client</span><span>Amount</span>
              <span>Due</span><span>Status</span><span>Actions</span>
            </div>
            {invoices.map(inv => (
              <div key={inv.id} style={s.tableRow}>
                <span style={s.mono}>{inv.invoice_number}</span>
                <span style={s.cell}>{inv.clients?.name ?? "—"}</span>
                <span style={s.cell}>₹{Number(inv.total).toLocaleString("en-IN")}</span>
                <span style={s.cell}>{inv.due_date ? new Date(inv.due_date).toLocaleDateString("en-IN") : "—"}</span>
                <span style={{ ...s.badge, ...statusColor(inv.status) }}>{inv.status}</span>
                <div style={s.actions}>
                  {inv.pdf_url && (
                    <a href={inv.pdf_url} target="_blank" rel="noreferrer" style={s.actionBtn}>
                      ↓ PDF
                    </a>
                  )}
                  {inv.status === "draft" && (
                    <button style={s.sendBtn} onClick={() => markSent(inv.id)}>
                      Mark sent
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}

function statusColor(status: string): React.CSSProperties {
  const map: Record<string, React.CSSProperties> = {
    draft:    { color: "#9e9688", borderColor: "#2a2a2a",   background: "#1c1c1c" },
    sent:     { color: "#60a5fa", borderColor: "#60a5fa44", background: "#60a5fa10" },
    paid:     { color: "#4ade80", borderColor: "#4ade8044", background: "#4ade8010" },
    overdue:  { color: "#f87171", borderColor: "#f8717144", background: "#f8717110" },
  };
  return map[status] ?? map.draft;
}

const s: Record<string, React.CSSProperties> = {
  page:        { minHeight: "100vh", background: "#0d0d0d", fontFamily: "'DM Sans', system-ui, sans-serif" },
  nav:         { borderBottom: "1px solid #2a2a2a", background: "#141414", padding: "0 32px", height: 56, display: "flex", alignItems: "center", justifyContent: "space-between" },
  wordmark:    { fontFamily: "Georgia, serif", fontSize: 18, color: "#e8d5b0" },
  navLinks:    { display: "flex", gap: 24 },
  navLink:     { fontSize: 13, color: "#6b6659", textDecoration: "none" },
  main:        { maxWidth: 900, margin: "0 auto", padding: "48px 24px" },
  h1:          { fontSize: 24, fontWeight: 600, color: "#e8e3da", marginBottom: 28 },
  muted:       { fontSize: 14, color: "#6b6659" },
  errorBox:    { border: "1px solid #f8717133", background: "#f8717114", color: "#fca5a5", borderRadius: 8, padding: "12px 14px", fontSize: 13, lineHeight: 1.5, marginBottom: 16 },
  table:       { display: "flex", flexDirection: "column", border: "1px solid #2a2a2a", borderRadius: 10, overflow: "hidden" },
  tableHeader: { display: "grid", gridTemplateColumns: "130px 1fr 100px 100px 90px 140px", padding: "10px 18px", background: "#1c1c1c", fontSize: 11, fontFamily: "monospace", color: "#6b6659", letterSpacing: "0.5px", textTransform: "uppercase" as any },
  tableRow:    { display: "grid", gridTemplateColumns: "130px 1fr 100px 100px 90px 140px", padding: "14px 18px", background: "#141414", borderTop: "1px solid #1f1f1f", alignItems: "center" },
  mono:        { fontFamily: "monospace", fontSize: 13, color: "#e8d5b0" },
  cell:        { fontSize: 13, color: "#b5afa5" },
  badge:       { fontSize: 11, fontFamily: "monospace", padding: "3px 8px", borderRadius: 4, border: "1px solid", display: "inline-block" },
  actions:     { display: "flex", gap: 8 },
  actionBtn:   { fontSize: 12, color: "#e8d5b0", textDecoration: "none", background: "none", border: "1px solid #3a3a3a", borderRadius: 5, padding: "4px 10px" },
  sendBtn:     { fontSize: 12, color: "#9e9688", background: "none", border: "1px solid #2a2a2a", borderRadius: 5, padding: "4px 10px", cursor: "pointer" },
};
