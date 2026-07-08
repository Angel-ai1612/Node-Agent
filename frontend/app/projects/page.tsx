"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { createClient } from "@/lib/supabase";
import { apiRequest } from "@/lib/api";

interface ProjectRow {
  id: string;
  title: string;
  status: string;
  budget: number;
  currency: string;
  end_date: string | null;
  created_at: string;
  clients: { name: string } | null;
}

interface Deliverable {
  id: string;
  title: string;
  due_date: string | null;
  status: "pending" | "in_progress" | "done";
}

interface ProjectDetail extends ProjectRow {
  deliverables: Deliverable[];
  clients: { name: string; phone: string | null; email: string | null } | null;
}

export default function ProjectsPage() {
  const router = useRouter();
  const supabase = createClient();
  const [token, setToken] = useState("");
  const [projects, setProjects] = useState<ProjectRow[]>([]);
  const [selected, setSelected] = useState<ProjectDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    supabase.auth.getSession().then(({ data: { session } }) => {
      if (!session) { router.push("/auth/login"); return; }
      setToken(session.access_token);
      apiRequest<ProjectRow[]>("/projects/", { token: session.access_token })
        .then(setProjects)
        .catch((err) => setError(err instanceof Error ? err.message : "Could not load projects."))
        .finally(() => setLoading(false));
    });
  }, []);

  async function openProject(id: string) {
    try {
      setError("");
      const detail = await apiRequest<ProjectDetail>(`/projects/${id}`, { token });
      setSelected(detail);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load project.");
    }
  }

  async function cycleDeliverable(d: Deliverable) {
    if (!selected) return;
    const next: Deliverable["status"] =
      d.status === "pending" ? "in_progress" : d.status === "in_progress" ? "done" : "pending";

    try {
      await apiRequest(`/projects/${selected.id}/deliverables/${d.id}`, {
        method: "PATCH",
        token,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: next }),
      });

      setSelected(prev => prev && {
        ...prev,
        deliverables: prev.deliverables.map(x => x.id === d.id ? { ...x, status: next } : x),
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update deliverable.");
    }
  }

  return (
    <div style={s.page}>
      <nav style={s.nav}>
        <span style={s.wordmark}>Node-Agent</span>
        <div style={s.navLinks}>
          <a href="/dashboard" style={s.navLink}>Dashboard</a>
          <a href="/clients" style={s.navLink}>Clients</a>
          <a href="/projects" style={{ ...s.navLink, color: "#e8d5b0" }}>Projects</a>
          <a href="/invoices" style={s.navLink}>Invoices</a>
          <a href="/chat" style={s.navLink}>Ask</a>
          <a href="/analytics" style={s.navLink}>Analytics</a>
        </div>
      </nav>

      <main style={s.main}>
        {selected ? (
          <>
            <button style={s.backBtn} onClick={() => setSelected(null)}>← Back to projects</button>
            <h1 style={s.h1}>{selected.title}</h1>
            <p style={s.sub}>
              {selected.clients?.name ?? "Unknown client"}
              {selected.end_date && ` · Due ${new Date(selected.end_date).toLocaleDateString("en-IN")}`}
            </p>

            <div style={s.grid2}>
              <div style={s.card}>
                <div style={s.cardLabel}>Budget</div>
                <div style={{ fontFamily: "monospace", fontSize: 22, fontWeight: 700, color: "#e8d5b0" }}>
                  ₹{Number(selected.budget).toLocaleString("en-IN")}
                </div>
              </div>
              <div style={s.card}>
                <div style={s.cardLabel}>Status</div>
                <span style={{ ...s.badge, ...statusColor(selected.status), fontSize: 13, padding: "5px 12px" }}>
                  {selected.status}
                </span>
              </div>
            </div>

            <div style={s.card}>
              <div style={s.cardLabel}>Deliverables — click to cycle status</div>
              {selected.deliverables.length === 0 ? (
                <p style={s.muted}>No deliverables extracted for this project.</p>
              ) : (
                <>
                  <div style={s.progressTrack}>
                    <div style={{
                      ...s.progressFill,
                      width: `${(selected.deliverables.filter(d => d.status === "done").length / selected.deliverables.length) * 100}%`,
                    }} />
                  </div>
                  <div style={{ fontSize: 11, color: "#6b6659", fontFamily: "monospace", marginBottom: 16 }}>
                    {selected.deliverables.filter(d => d.status === "done").length}/{selected.deliverables.length} done
                  </div>
                  {selected.deliverables.map(d => (
                    <div key={d.id} style={s.delivRow} onClick={() => cycleDeliverable(d)}>
                      <span style={{ ...s.delivIcon, ...delivIconStyle(d.status) }}>
                        {d.status === "done" ? "✓" : d.status === "in_progress" ? "⟳" : "○"}
                      </span>
                      <div style={{ flex: 1 }}>
                        <div style={{ fontSize: 13, color: d.status === "done" ? "#6b6659" : "#e8e3da", textDecoration: d.status === "done" ? "line-through" : "none" }}>
                          {d.title}
                        </div>
                      </div>
                      {d.due_date && (
                        <span style={{ fontSize: 11, color: "#6b6659", fontFamily: "monospace" }}>
                          {new Date(d.due_date).toLocaleDateString("en-IN")}
                        </span>
                      )}
                    </div>
                  ))}
                </>
              )}
            </div>
          </>
        ) : (
          <>
            <h1 style={s.h1}>Projects</h1>
            {error ? <div style={s.errorBox}>{error}</div> : loading ? <p style={s.muted}>Loading…</p> : projects.length === 0 ? (
              <p style={s.muted}>No projects yet. Upload a document and run the agent to create your first project.</p>
            ) : (
              <div style={s.list}>
                {projects.map(p => {
                  return (
                    <div key={p.id} style={s.projCard} onClick={() => openProject(p.id)}>
                      <div>
                        <div style={{ fontSize: 15, fontWeight: 600, color: "#e8e3da", marginBottom: 3 }}>{p.title}</div>
                        <div style={{ fontSize: 12, color: "#6b6659" }}>
                          {p.clients?.name ?? "Unknown client"}
                          {p.end_date && ` · Due ${new Date(p.end_date).toLocaleDateString("en-IN")}`}
                        </div>
                      </div>
                      <div style={{ textAlign: "right" }}>
                        <div style={{ fontFamily: "monospace", fontSize: 15, fontWeight: 700, color: "#e8d5b0", marginBottom: 4 }}>
                          ₹{Number(p.budget).toLocaleString("en-IN")}
                        </div>
                        <span style={{ ...s.badge, ...statusColor(p.status) }}>{p.status}</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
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

function delivIconStyle(status: string): React.CSSProperties {
  if (status === "done") return { color: "#4ade80", borderColor: "#4ade8044", background: "#4ade8010" };
  if (status === "in_progress") return { color: "#e8d5b0", borderColor: "#e8d5b044", background: "#e8d5b010" };
  return { color: "#6b6659", borderColor: "#2a2a2a", background: "#1c1c1c" };
}

const s: Record<string, React.CSSProperties> = {
  page:          { minHeight: "100vh", background: "#0d0d0d", fontFamily: "'DM Sans', system-ui, sans-serif" },
  nav:           { borderBottom: "1px solid #2a2a2a", background: "#141414", padding: "0 32px", height: 56, display: "flex", alignItems: "center", justifyContent: "space-between" },
  wordmark:      { fontFamily: "Georgia, serif", fontSize: 18, color: "#e8d5b0" },
  navLinks:      { display: "flex", gap: 24 },
  navLink:       { fontSize: 13, color: "#6b6659", textDecoration: "none" },
  main:          { maxWidth: 900, margin: "0 auto", padding: "48px 24px" },
  h1:            { fontSize: 24, fontWeight: 600, color: "#e8e3da", marginBottom: 8 },
  sub:           { fontSize: 13, color: "#6b6659", marginBottom: 28 },
  muted:         { fontSize: 14, color: "#6b6659" },
  errorBox:      { border: "1px solid #f8717133", background: "#f8717114", color: "#fca5a5", borderRadius: 8, padding: "12px 14px", fontSize: 13, lineHeight: 1.5, marginBottom: 16 },
  backBtn:       { background: "none", border: "1px solid #2a2a2a", borderRadius: 6, color: "#6b6659", fontSize: 12, padding: "6px 14px", cursor: "pointer", marginBottom: 20 },
  list:          { display: "flex", flexDirection: "column", gap: 12 },
  projCard:      { background: "#141414", border: "1px solid #2a2a2a", borderRadius: 10, padding: "18px 22px", display: "flex", justifyContent: "space-between", alignItems: "center", cursor: "pointer" },
  grid2:         { display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16, marginBottom: 20, marginTop: 24 },
  card:          { background: "#141414", border: "1px solid #2a2a2a", borderRadius: 10, padding: "20px 22px", marginBottom: 20 },
  cardLabel:     { fontFamily: "monospace", fontSize: 10, color: "#6b6659", textTransform: "uppercase", letterSpacing: "1px", marginBottom: 12 },
  badge:         { fontSize: 11, fontFamily: "monospace", padding: "2px 8px", borderRadius: 4, border: "1px solid", display: "inline-block" },
  progressTrack: { height: 5, background: "#1c1c1c", borderRadius: 3, overflow: "hidden", marginBottom: 8 },
  progressFill:  { height: "100%", background: "#4ade80", borderRadius: 3, transition: "width 0.4s" },
  delivRow:      { display: "flex", alignItems: "center", gap: 12, padding: "10px 0", borderBottom: "1px solid #1f1f1f", cursor: "pointer" },
  delivIcon:     { width: 22, height: 22, borderRadius: 6, border: "1px solid", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 12, flexShrink: 0 },
};
