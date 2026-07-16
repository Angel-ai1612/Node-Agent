"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AppNav } from "@/components/AppNav";
import { createClient } from "@/lib/supabase";
import { apiRequest } from "@/lib/api";

interface Summary {
  outstanding_inr: number;
  collected_this_month_inr: number;
  active_projects: number;
  total_clients: number;
  overdue_invoices: number;
  pending_deliverables: number;
  total_documents: number;
  indexed_documents: number;
  failed_documents: number;
  total_projects: number;
  total_deliverables: number;
  total_invoices: number;
  draft_invoices: number;
  sent_invoices: number;
  paid_invoices: number;
  revenue_total: number;
  pending_total: number;
  ask_queries_today: number;
  uploads_today: number;
  agent_runs_today: number;
  recent_activity: Activity[];
}

interface Activity {
  id: string;
  type: string;
  status: string;
  summary?: string | null;
  created_at: string;
}

interface MonthRevenue {
  month: string;
  label: string;
  revenue_inr: number;
}

interface ClientRow {
  client_id: string;
  name: string;
  company: string | null;
  total_revenue_inr: number;
  invoice_count: number;
}

export default function AnalyticsPage() {
  const router = useRouter();
  const supabase = createClient();
  const [token, setToken] = useState("");
  const [summary, setSummary] = useState<Summary | null>(null);
  const [revenue, setRevenue] = useState<MonthRevenue[]>([]);
  const [clients, setClients] = useState<ClientRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    supabase.auth.getSession().then(async ({ data: { session } }) => {
      if (!session) { router.push("/auth/login"); return; }
      const tok = session.access_token;
      setToken(tok);
      await loadAnalytics(tok, true);
    });
  }, []);

  async function loadAnalytics(tok: string, initial = false) {
    if (initial) setLoading(true);
    else setRefreshing(true);
    setError("");
    try {
      const [sum, rev, cli] = await Promise.all([
        apiRequest<Summary>("/analytics/summary", { token: tok }),
        apiRequest<MonthRevenue[]>("/analytics/revenue", { token: tok }),
        apiRequest<ClientRow[]>("/analytics/clients", { token: tok }),
      ]);
      setSummary(sum);
      setRevenue(rev);
      setClients(cli);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load analytics.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }

  const maxRevenue = Math.max(...revenue.map(r => r.revenue_inr), 1);

  return (
    <div style={s.page}>
      <AppNav active="analytics" />

      <main style={s.main}>
        <div style={s.header}>
          <h1 style={s.h1}>Analytics</h1>
          <button
            type="button"
            style={{ ...s.refreshButton, opacity: refreshing || !token ? 0.6 : 1 }}
            onClick={() => loadAnalytics(token)}
            disabled={refreshing || !token}
          >
            {refreshing ? "Refreshing…" : "Refresh"}
          </button>
        </div>

        {error && <div style={s.errorBox}>{error}</div>}
        {loading ? <p style={s.muted}>Loading analytics…</p> : summary ? (
          <>
            <div style={s.section}>
              <h2 style={s.sectionTitle}>Invoices</h2>
              <div style={s.kpiGrid}>
                <KpiCard label="Total invoices" value={String(summary.total_invoices)} sub={`${summary.draft_invoices} draft · ${summary.sent_invoices} sent`} color="#e8d5b0" />
                <KpiCard label="Paid invoices" value={String(summary.paid_invoices)} sub="included in revenue" color="#4ade80" />
                <KpiCard label="Revenue total" value={`₹${fmt(summary.revenue_total)}`} sub="paid invoices" color="#4ade80" />
                <KpiCard label="Pending total" value={`₹${fmt(summary.pending_total)}`} sub="draft + sent + overdue" color="#fb923c" />
              </div>
            </div>

            <div style={s.kpiGrid}>
              <KpiCard label="Outstanding" value={`₹${fmt(summary.outstanding_inr)}`} sub="sent + overdue" color="#f87171" />
              <KpiCard label="Collected this month" value={`₹${fmt(summary.collected_this_month_inr)}`} sub="paid invoices" color="#4ade80" />
              <KpiCard label="Active projects" value={String(summary.active_projects)} sub={`${summary.total_projects} projects total`} color="#60a5fa" />
              <KpiCard label="Total clients" value={String(summary.total_clients)} sub="all time" color="#e8d5b0" />
              <KpiCard label="Overdue invoices" value={String(summary.overdue_invoices)} sub="need follow-up" color="#fb923c" />
              <KpiCard label="Pending deliverables" value={String(summary.pending_deliverables)} sub={`${summary.total_deliverables} deliverables total`} color="#a78bfa" />
            </div>

            <div style={s.section}>
              <h2 style={s.sectionTitle}>Product activity today</h2>
              <div style={s.kpiGrid}>
                <KpiCard label="Ask queries" value={String(summary.ask_queries_today)} sub="grounded document questions" color="#60a5fa" />
                <KpiCard label="Uploads" value={String(summary.uploads_today)} sub={`${summary.indexed_documents} indexed · ${summary.failed_documents} failed total`} color="#e8d5b0" />
                <KpiCard label="Agent runs" value={String(summary.agent_runs_today)} sub={`${summary.total_documents} documents total`} color="#a78bfa" />
              </div>
            </div>

            <div style={s.section}>
              <h2 style={s.sectionTitle}>Recent activity</h2>
              {summary.recent_activity.length === 0 ? <p style={s.muted}>No activity recorded yet.</p> : <div style={s.activityList}>
                {summary.recent_activity.map((activity) => <div key={`${activity.type}-${activity.id}`} style={s.activityRow}>
                  <div><div style={s.activityType}>{activity.type.replace(/_/g, " ")}</div>{activity.summary && <div style={s.activitySummary}>{activity.summary}</div>}</div>
                  <div style={s.activityMeta}>{activity.status} · {new Date(activity.created_at).toLocaleString()}</div>
                </div>)}
              </div>}
            </div>

            {/* Revenue chart */}
            <div style={s.section}>
              <h2 style={s.sectionTitle}>Revenue — last 12 months</h2>
              <div style={s.chart}>
                {revenue.map((m) => (
                  <div key={m.month} style={s.barCol}>
                    <div style={s.barLabel}>₹{m.revenue_inr > 0 ? fmt(m.revenue_inr) : "0"}</div>
                    <div style={s.barTrack}>
                      <div style={{
                        ...s.bar,
                        height: `${Math.max((m.revenue_inr / maxRevenue) * 100, m.revenue_inr > 0 ? 4 : 0)}%`,
                        background: m.revenue_inr > 0 ? "#e8d5b0" : "#2a2a2a",
                      }} />
                    </div>
                    <div style={s.barMonth}>{m.label.split(" ")[0]}</div>
                  </div>
                ))}
              </div>
            </div>

            {/* Client leaderboard */}
            <div style={s.section}>
              <h2 style={s.sectionTitle}>Top clients by revenue</h2>
              {clients.length === 0 ? (
                <p style={s.muted}>No paid invoices yet.</p>
              ) : (
                <div style={s.table}>
                  <div style={s.tableHead}>
                    <span>#</span><span>Client</span><span>Invoices</span><span>Revenue</span>
                  </div>
                  {clients.map((c, i) => (
                    <div key={c.client_id} style={s.tableRow}>
                      <span style={s.rank}>{i + 1}</span>
                      <div>
                        <div style={s.clientName}>{c.name}</div>
                        {c.company && <div style={s.clientCo}>{c.company}</div>}
                      </div>
                      <span style={s.cell}>{c.invoice_count}</span>
                      <span style={{ ...s.cell, color: "#4ade80", fontFamily: "monospace" }}>
                        ₹{fmt(c.total_revenue_inr)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </>
        ) : !error ? <p style={s.muted}>No analytics are available yet.</p> : null}
      </main>
    </div>
  );
}

function KpiCard({ label, value, sub, color }: { label: string; value: string; sub: string; color: string }) {
  return (
    <div style={{ ...kpi.card, borderColor: `${color}22` }}>
      <div style={{ ...kpi.value, color }}>{value}</div>
      <div style={kpi.label}>{label}</div>
      <div style={kpi.sub}>{sub}</div>
    </div>
  );
}

function fmt(n: number): string {
  if (n >= 100000) return `${(n / 100000).toFixed(1)}L`;
  if (n >= 1000) return `${(n / 1000).toFixed(1)}k`;
  return n.toLocaleString("en-IN");
}

const kpi: Record<string, React.CSSProperties> = {
  card:  { background: "#141414", border: "1px solid #2a2a2a", borderRadius: 10, padding: "20px 22px", display: "flex", flexDirection: "column", gap: 4 },
  value: { fontSize: 26, fontWeight: 700, fontFamily: "monospace", letterSpacing: "-1px" },
  label: { fontSize: 13, color: "#9e9688", fontWeight: 500 },
  sub:   { fontSize: 11, color: "#6b6659" },
};

const s: Record<string, React.CSSProperties> = {
  page:        { minHeight: "100vh", background: "#0d0d0d", fontFamily: "'DM Sans', system-ui, sans-serif" },
  nav:         { borderBottom: "1px solid #2a2a2a", background: "#141414", padding: "0 32px", height: 56, display: "flex", alignItems: "center", justifyContent: "space-between" },
  wordmark:    { fontFamily: "Georgia, serif", fontSize: 18, color: "#e8d5b0" },
  navLinks:    { display: "flex", gap: 24 },
  navLink:     { fontSize: 13, color: "#6b6659", textDecoration: "none" },
  navLinkActive: { color: "#e8d5b0" },
  main:        { maxWidth: 1000, margin: "0 auto", padding: "48px 24px" },
  header:      { display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16, marginBottom: 28 },
  h1:          { fontSize: 24, fontWeight: 600, color: "#e8e3da", margin: 0 },
  refreshButton:{ background: "#e8d5b010", border: "1px solid #e8d5b033", color: "#e8d5b0", borderRadius: 7, padding: "8px 14px", fontSize: 12, cursor: "pointer" },
  muted:       { fontSize: 14, color: "#6b6659" },
  errorBox:    { border: "1px solid #f8717133", background: "#f8717114", color: "#fca5a5", borderRadius: 8, padding: "12px 14px", fontSize: 13, lineHeight: 1.5 },
  kpiGrid:     { display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 12, marginBottom: 40 },
  section:     { marginBottom: 40 },
  sectionTitle:{ fontSize: 13, fontFamily: "monospace", letterSpacing: "1px", textTransform: "uppercase" as any, color: "#6b6659", marginBottom: 16 },
  chart:       { display: "flex", gap: 8, alignItems: "flex-end", height: 200, background: "#141414", border: "1px solid #2a2a2a", borderRadius: 10, padding: "16px 20px 12px" },
  barCol:      { flex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: 4, height: "100%" },
  barLabel:    { fontSize: 9, fontFamily: "monospace", color: "#6b6659", textAlign: "center" as any, minHeight: 14 },
  barTrack:    { flex: 1, width: "100%", display: "flex", alignItems: "flex-end" },
  bar:         { width: "100%", borderRadius: "3px 3px 0 0", minHeight: 2, transition: "height 0.3s" },
  barMonth:    { fontSize: 10, color: "#6b6659", fontFamily: "monospace" },
  table:       { border: "1px solid #2a2a2a", borderRadius: 10, overflow: "hidden" },
  tableHead:   { display: "grid", gridTemplateColumns: "40px 1fr 80px 120px", padding: "10px 18px", background: "#1c1c1c", fontSize: 11, fontFamily: "monospace", color: "#6b6659", textTransform: "uppercase" as any, letterSpacing: "0.5px" },
  tableRow:    { display: "grid", gridTemplateColumns: "40px 1fr 80px 120px", padding: "14px 18px", background: "#141414", borderTop: "1px solid #1c1c1c", alignItems: "center" },
  rank:        { fontSize: 13, fontFamily: "monospace", color: "#6b6659" },
  clientName:  { fontSize: 14, color: "#e8e3da", fontWeight: 500 },
  clientCo:    { fontSize: 12, color: "#6b6659", marginTop: 2 },
  cell:        { fontSize: 13, color: "#9e9688" },
  activityList:{ border: "1px solid #2a2a2a", borderRadius: 10, overflow: "hidden" },
  activityRow: { padding: "12px 16px", background: "#141414", borderTop: "1px solid #242424", display: "flex", justifyContent: "space-between", gap: 16 },
  activityType:{ color: "#d5d0c7", fontSize: 12, textTransform: "capitalize" }, activitySummary: { color: "#817b72", fontSize: 11, marginTop: 3 }, activityMeta: { color: "#6b6659", fontSize: 10, fontFamily: "monospace", whiteSpace: "nowrap" },
};
