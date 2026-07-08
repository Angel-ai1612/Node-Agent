"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { createClient } from "@/lib/supabase";
import { apiRequest } from "@/lib/api";

interface ClientRow {
  id: string;
  name: string;
  company: string | null;
  phone: string | null;
  email: string | null;
  created_at: string;
}

interface ClientDetail extends ClientRow {
  notes: string | null;
  projects: { id: string; title: string; status: string; budget: number; created_at: string }[];
}

export default function ClientsPage() {
  const router = useRouter();
  const supabase = createClient();
  const [token, setToken] = useState("");
  const [clients, setClients] = useState<ClientRow[]>([]);
  const [selected, setSelected] = useState<ClientDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    supabase.auth.getSession().then(({ data: { session } }) => {
      if (!session) { router.push("/auth/login"); return; }
      setToken(session.access_token);
      apiRequest<ClientRow[]>("/clients/", { token: session.access_token })
        .then(setClients)
        .catch((err) => setError(err instanceof Error ? err.message : "Could not load clients."))
        .finally(() => setLoading(false));
    });
  }, []);

  async function openClient(id: string) {
    setDetailLoading(true);
    setError("");
    try {
      const detail = await apiRequest<ClientDetail>(`/clients/${id}`, { token });
      setSelected(detail);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load client.");
    } finally {
      setDetailLoading(false);
    }
  }

  return (
    <div style={s.page}>
      <nav style={s.nav}>
        <span style={s.wordmark}>Node-Agent</span>
        <div style={s.navLinks}>
          <a href="/dashboard" style={s.navLink}>Dashboard</a>
          <a href="/clients" style={{ ...s.navLink, color: "#e8d5b0" }}>Clients</a>
          <a href="/projects" style={s.navLink}>Projects</a>
          <a href="/invoices" style={s.navLink}>Invoices</a>
          <a href="/chat" style={s.navLink}>Ask</a>
          <a href="/analytics" style={s.navLink}>Analytics</a>
        </div>
      </nav>

      <main style={s.main}>
        {selected ? (
          <>
            <button style={s.backBtn} onClick={() => setSelected(null)}>← Back to clients</button>
            <h1 style={s.h1}>{selected.name}</h1>
            {selected.company && <p style={s.sub}>{selected.company}</p>}

            <div style={s.grid2}>
              <div style={s.card}>
                <div style={s.cardLabel}>Contact</div>
                {[["Phone", selected.phone], ["Email", selected.email]].filter(([, v]) => v).map(([k, v]) => (
                  <div key={k} style={s.row}>
                    <span style={s.rowLabel}>{k}</span>
                    <span style={s.rowValue}>{v}</span>
                  </div>
                ))}
                {!selected.phone && !selected.email && <p style={s.muted}>No contact details extracted.</p>}
              </div>
              <div style={s.card}>
                <div style={s.cardLabel}>Overview</div>
                <div style={s.row}>
                  <span style={s.rowLabel}>Projects</span>
                  <span style={s.rowValue}>{selected.projects?.length ?? 0}</span>
                </div>
                <div style={s.row}>
                  <span style={s.rowLabel}>Active projects</span>
                  <span style={s.rowValue}>{selected.projects?.filter(p => p.status === "active").length ?? 0}</span>
                </div>
              </div>
            </div>

            {selected.notes && (
              <div style={{ ...s.card, marginBottom: 20 }}>
                <div style={s.cardLabel}>Agent notes</div>
                <p style={{ fontSize: 13, color: "#b5afa5", lineHeight: 1.7, margin: 0 }}>{selected.notes}</p>
              </div>
            )}

            <div style={s.card}>
              <div style={s.cardLabel}>Projects</div>
              {(!selected.projects || selected.projects.length === 0) ? (
                <p style={s.muted}>No projects yet.</p>
              ) : selected.projects.map(p => (
                <div key={p.id} style={s.projRow}>
                  <div>
                    <div style={{ fontSize: 14, color: "#e8e3da", fontWeight: 500 }}>{p.title}</div>
                    <div style={{ fontSize: 12, color: "#6b6659", marginTop: 2 }}>
                      {new Date(p.created_at).toLocaleDateString("en-IN")}
                    </div>
                  </div>
                  <div style={{ textAlign: "right" }}>
                    <div style={{ fontFamily: "monospace", fontSize: 13, color: "#e8d5b0", fontWeight: 700 }}>
                      ₹{Number(p.budget).toLocaleString("en-IN")}
                    </div>
                    <span style={{ ...s.badge, ...statusColor(p.status) }}>{p.status}</span>
                  </div>
                </div>
              ))}
            </div>
          </>
        ) : (
          <>
            <h1 style={s.h1}>Clients</h1>
            {error ? <div style={s.errorBox}>{error}</div> : loading ? <p style={s.muted}>Loading…</p> : clients.length === 0 ? (
              <p style={s.muted}>No clients yet. Upload a document and run the agent to extract your first client.</p>
            ) : (
              <div style={s.cardGrid}>
                {clients.map(c => (
                  <div key={c.id} style={s.clientCard} onClick={() => openClient(c.id)}>
                    <div style={s.avatar}>{c.name[0]?.toUpperCase()}</div>
                    <div style={{ fontSize: 15, fontWeight: 600, color: "#e8e3da", marginBottom: 3 }}>{c.name}</div>
                    {c.company && <div style={{ fontSize: 12, color: "#6b6659", marginBottom: 10 }}>{c.company}</div>}
                    <div style={{ display: "flex", gap: 12, fontSize: 12, color: "#6b6659", flexWrap: "wrap" }}>
                      {c.phone && <span>📞 {c.phone}</span>}
                      {c.email && <span>✉ {c.email}</span>}
                    </div>
                  </div>
                ))}
              </div>
            )}
            {detailLoading && <p style={s.muted}>Loading client…</p>}
          </>
        )}
      </main>
    </div>
  );
}

function statusColor(status: string): React.CSSProperties {
  const map: Record<string, React.CSSProperties> = {
    active:    { color: "#4ade80", borderColor: "#4ade8044", background: "#4ade8010" },
    completed: { color: "#60a5fa", borderColor: "#60a5fa44", background: "#60a5fa10" },
    paused:    { color: "#9e9688", borderColor: "#2a2a2a",   background: "#1c1c1c" },
    cancelled: { color: "#f87171", borderColor: "#f8717144", background: "#f8717110" },
  };
  return map[status] ?? map.active;
}

const s: Record<string, React.CSSProperties> = {
  page:       { minHeight: "100vh", background: "#0d0d0d", fontFamily: "'DM Sans', system-ui, sans-serif" },
  nav:        { borderBottom: "1px solid #2a2a2a", background: "#141414", padding: "0 32px", height: 56, display: "flex", alignItems: "center", justifyContent: "space-between" },
  wordmark:   { fontFamily: "Georgia, serif", fontSize: 18, color: "#e8d5b0" },
  navLinks:   { display: "flex", gap: 24 },
  navLink:    { fontSize: 13, color: "#6b6659", textDecoration: "none" },
  main:       { maxWidth: 900, margin: "0 auto", padding: "48px 24px" },
  h1:         { fontSize: 24, fontWeight: 600, color: "#e8e3da", marginBottom: 8 },
  sub:        { fontSize: 13, color: "#6b6659", marginBottom: 28 },
  muted:      { fontSize: 14, color: "#6b6659" },
  errorBox:   { border: "1px solid #f8717133", background: "#f8717114", color: "#fca5a5", borderRadius: 8, padding: "12px 14px", fontSize: 13, lineHeight: 1.5, marginBottom: 16 },
  backBtn:    { background: "none", border: "1px solid #2a2a2a", borderRadius: 6, color: "#6b6659", fontSize: 12, padding: "6px 14px", cursor: "pointer", marginBottom: 20 },
  cardGrid:   { display: "grid", gridTemplateColumns: "repeat(2, 1fr)", gap: 12 },
  clientCard: { background: "#141414", border: "1px solid #2a2a2a", borderRadius: 10, padding: "20px 22px", cursor: "pointer" },
  avatar:     { width: 40, height: 40, borderRadius: 10, background: "#e8d5b018", border: "1px solid #e8d5b044", display: "flex", alignItems: "center", justifyContent: "center", fontFamily: "Georgia, serif", fontSize: 18, color: "#e8d5b0", fontWeight: 700, marginBottom: 12 },
  grid2:      { display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16, marginBottom: 20, marginTop: 24 },
  card:       { background: "#141414", border: "1px solid #2a2a2a", borderRadius: 10, padding: "20px 22px", marginBottom: 20 },
  cardLabel:  { fontFamily: "monospace", fontSize: 10, color: "#6b6659", textTransform: "uppercase", letterSpacing: "1px", marginBottom: 12 },
  row:        { display: "flex", justifyContent: "space-between", marginBottom: 9, fontSize: 13 },
  rowLabel:   { color: "#6b6659" },
  rowValue:   { color: "#e8e3da", fontWeight: 500 },
  projRow:    { display: "flex", justifyContent: "space-between", alignItems: "center", padding: "12px 0", borderBottom: "1px solid #1f1f1f" },
  badge:      { fontSize: 11, fontFamily: "monospace", padding: "2px 8px", borderRadius: 4, border: "1px solid", display: "inline-block", marginTop: 4 },
};
