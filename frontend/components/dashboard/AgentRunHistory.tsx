"use client";

import { useEffect, useState } from "react";
import { apiRequest, getErrorMessage } from "@/lib/api";

interface Deliverable { title: string; due_date?: string | null; }
interface Extraction {
  client?: { name?: string | null; company?: string | null } | null;
  project?: { title?: string | null; budget?: number | null; currency?: string; deadline?: string | null; end_date?: string | null; deliverables?: Deliverable[] } | null;
}
interface Action { tool: string; success: boolean; error?: string | null; }
interface AgentRun {
  id: string;
  document_filename?: string | null;
  status: string;
  intent?: string | null;
  summary?: string | null;
  extraction?: Extraction | null;
  confidence?: number | null;
  needs_human_review?: boolean;
  actions?: Action[];
  error?: string | null;
  created_at: string;
}

export function AgentRunHistory({ token, refreshKey }: { token: string; refreshKey: number }) {
  const [runs, setRuns] = useState<AgentRun[]>([]);
  const [selected, setSelected] = useState<AgentRun | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!token) return;
    apiRequest<AgentRun[]>("/agent/runs", { token })
      .then(setRuns)
      .catch((err: unknown) => setError(getErrorMessage(err, "Could not load agent history.")));
  }, [token, refreshKey]);

  async function openRun(runId: string) {
    try {
      setError("");
      setSelected(await apiRequest<AgentRun>(`/agent/runs/${runId}`, { token }));
    } catch (err: unknown) {
      setError(getErrorMessage(err, "Could not load agent run details."));
    }
  }

  return <div style={s.section}>
    <h2 style={s.title}>Agent history</h2>
    {error && <div style={s.error}>{error}</div>}
    {runs.length === 0 ? <p style={s.muted}>No agent runs yet.</p> : <div style={s.list}>
      {runs.map((run) => <button key={run.id} style={s.row} onClick={() => openRun(run.id)}>
        <span><strong style={s.filename}>{run.document_filename || "Document"}</strong><span style={s.rowMeta}>{run.intent?.replace(/_/g, " ") || "unclassified"} · {new Date(run.created_at).toLocaleString()}</span></span>
        <span style={{ ...s.status, color: run.status === "completed" ? "#4ade80" : run.status === "failed" ? "#f87171" : "#60a5fa" }}>{run.status}</span>
      </button>)}
    </div>}
    {selected && <RunDetails run={selected} />}
  </div>;
}

function RunDetails({ run }: { run: AgentRun }) {
  const client = run.extraction?.client;
  const project = run.extraction?.project;
  return <div style={s.details}>
    <div style={s.detailHeader}><strong>Run details</strong><span>{Math.round((run.confidence || 0) * 100)}% confidence{run.needs_human_review ? " · review required" : ""}</span></div>
    <div style={s.grid}>
      <Detail label="Client" value={[client?.name, client?.company].filter(Boolean).join(" · ") || "Not extracted"} />
      <Detail label="Project" value={project?.title || "Not extracted"} />
      <Detail label="Budget" value={project?.budget != null ? `${project.currency || "INR"} ${project.budget.toLocaleString("en-IN")}` : "Not extracted"} />
      <Detail label="Deadline" value={project?.deadline || project?.end_date || "Not extracted"} />
    </div>
    {(project?.deliverables?.length || 0) > 0 && <div style={s.block}><span style={s.label}>Deliverables</span><ul style={s.items}>{project!.deliverables!.map((item, index) => <li key={`${item.title}-${index}`}>{item.title}{item.due_date ? ` · ${item.due_date}` : ""}</li>)}</ul></div>}
    <div style={s.block}><span style={s.label}>Actions</span><div style={s.actions}>{(run.actions || []).length ? run.actions!.map((action, index) => <span key={`${action.tool}-${index}`} style={{ ...s.action, color: action.success ? "#4ade80" : "#f87171" }}>{action.tool.replace(/_/g, " ")}: {action.success ? "done" : "failed"}</span>) : <span style={s.muted}>No writes performed.</span>}</div></div>
    {run.summary && <p style={s.summary}>{run.summary}</p>}
    {run.error && <p style={s.error}>{run.error}</p>}
  </div>;
}

function Detail({ label, value }: { label: string; value: string }) {
  return <div><span style={s.label}>{label}</span><div style={s.value}>{value}</div></div>;
}

const s: Record<string, React.CSSProperties> = {
  section: { marginTop: 40 }, title: { fontSize: 13, fontWeight: 600, color: "#9e9688", textTransform: "uppercase", letterSpacing: "1px", marginBottom: 16 },
  list: { border: "1px solid #2a2a2a", borderRadius: 10, overflow: "hidden" }, row: { width: "100%", border: 0, borderTop: "1px solid #242424", background: "#141414", padding: "12px 16px", display: "flex", justifyContent: "space-between", alignItems: "center", textAlign: "left", cursor: "pointer" },
  filename: { display: "block", color: "#e8e3da", fontSize: 13 }, rowMeta: { display: "block", color: "#6b6659", fontSize: 11, marginTop: 3 }, status: { fontSize: 11, fontFamily: "monospace" },
  details: { marginTop: 12, border: "1px solid #2a2a2a", borderRadius: 10, background: "#101010", padding: 16 }, detailHeader: { display: "flex", justifyContent: "space-between", color: "#b5afa5", fontSize: 12, marginBottom: 14 }, grid: { display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 },
  label: { display: "block", color: "#6b6659", fontSize: 10, fontFamily: "monospace", textTransform: "uppercase", marginBottom: 3 }, value: { color: "#d5d0c7", fontSize: 12 }, block: { marginTop: 14 }, items: { color: "#b5afa5", fontSize: 12, margin: "5px 0 0", paddingLeft: 18, lineHeight: 1.6 }, actions: { display: "flex", gap: 6, flexWrap: "wrap" }, action: { border: "1px solid #2a2a2a", borderRadius: 4, padding: "2px 6px", fontSize: 10, fontFamily: "monospace" },
  summary: { color: "#b5afa5", fontSize: 12, lineHeight: 1.55, margin: "14px 0 0" }, muted: { color: "#6b6659", fontSize: 12 }, error: { color: "#f87171", fontSize: 12, lineHeight: 1.5 },
};
