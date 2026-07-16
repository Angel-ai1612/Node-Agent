"use client";

import { useEffect, useRef, useState } from "react";
import { apiRequest, getErrorMessage } from "@/lib/api";

interface ToolCall { tool: string; success: boolean; output: Record<string, unknown>; error?: string; }
interface ExtractedDeliverable { title: string; description?: string | null; due_date?: string | null; }
interface Extraction {
  client?: { name?: string | null; company?: string | null; email?: string | null; phone?: string | null } | null;
  project?: { title?: string | null; budget?: number | null; currency?: string; deadline?: string | null; end_date?: string | null; deliverables?: ExtractedDeliverable[] } | null;
  raw_notes?: string | null;
}
interface RunResult {
  run_id: string; status: string; intent?: string; summary?: string; client_id?: string; project_id?: string;
  confidence?: number; needs_human_review?: boolean; actions?: ToolCall[]; extraction?: Extraction | null;
}
interface AgentRunCardProps { docId: string; token: string; autoRun?: boolean; onComplete?: () => void; reviewedRun?: { runId: string; status: string } | null; }

function actionLabel(action: ToolCall): string {
  const name = action.tool.replace(/_/g, " ");
  if (!action.success) return `Failed ${name}`;
  if (action.tool === "create_deliverables") {
    const inserted = Number(action.output?.inserted ?? 0);
    const skipped = Number(action.output?.skipped ?? 0);
    return `${inserted} deliverables added${skipped ? ` · ${skipped} reused` : ""}`;
  }
  const outcome = typeof action.output?.action === "string" ? action.output.action : "completed";
  return `${name}: ${outcome}`;
}

export function AgentRunCard({ docId, token, autoRun = false, onComplete, reviewedRun }: AgentRunCardProps) {
  const [status, setStatus] = useState<"idle" | "running" | "pending_review" | "applied" | "rejected" | "completed" | "failed">("idle");
  const [result, setResult] = useState<RunResult | null>(null);
  const [error, setError] = useState("");
  const didAutoRun = useRef(false);

  useEffect(() => {
    if (autoRun && !didAutoRun.current && docId && token) { didAutoRun.current = true; void triggerRun(); }
  }, [autoRun, docId, token]);

  useEffect(() => {
    if (!result || reviewedRun?.runId !== result.run_id) return;
    if (["applied", "rejected", "failed"].includes(reviewedRun.status)) {
      setStatus(reviewedRun.status as "applied" | "rejected" | "failed");
    }
  }, [reviewedRun, result]);

  async function triggerRun() {
    setStatus("running"); setError(""); setResult(null);
    try {
      const data = await apiRequest<RunResult>(`/agent/run/${docId}`, { method: "POST", token });
      const nextStatus = data.status === "pending_review" ? "pending_review" : data.status === "completed" ? "completed" : "failed";
      setResult(data); setStatus(nextStatus);
      if (nextStatus === "pending_review" || nextStatus === "completed") onComplete?.();
    } catch (err: unknown) {
      setError(getErrorMessage(err, "Agent run failed")); setStatus("failed");
    }
  }

  return <div style={s.card}>
    <div style={s.header}><span style={s.title}>Agent</span>{status === "idle" && <button style={s.runButton} onClick={triggerRun}>Run agent</button>}<span style={s.status}>{status}</span></div>
    {status === "running" && <p style={s.muted}>Reading the indexed document and planning safe actions...</p>}
    {status === "pending_review" && <p style={s.reviewNotice}>Extraction is ready. Review it in Agent history below before any records are changed.</p>}
    {status === "applied" && <p style={s.appliedNotice}>Reviewed changes were applied successfully.</p>}
    {status === "rejected" && <p style={s.rejectedNotice}>This extraction was rejected. No changes were applied.</p>}
    {result && <div style={s.result}>
      {result.intent && <div style={s.meta}>Intent: <strong>{result.intent.replace(/_/g, " ")}</strong></div>}
      <div style={s.meta}>Confidence: <strong>{Math.round((result.confidence ?? 0) * 100)}%</strong>{result.needs_human_review ? " - review required" : ""}</div>
      {result.extraction?.client && <div style={s.extractedBlock}>
        <div style={s.extractedTitle}>Client</div>
        <div style={s.extractedValue}>{result.extraction.client.name || "Name not found"}{result.extraction.client.company ? ` · ${result.extraction.client.company}` : ""}</div>
        {(result.extraction.client.email || result.extraction.client.phone) && <div style={s.extractedMeta}>{[result.extraction.client.email, result.extraction.client.phone].filter(Boolean).join(" · ")}</div>}
      </div>}
      {result.extraction?.project && <div style={s.extractedBlock}>
        <div style={s.extractedTitle}>Project</div>
        <div style={s.extractedValue}>{result.extraction.project.title || "Title not found"}</div>
        <div style={s.extractedMeta}>
          {result.extraction.project.budget != null ? `${result.extraction.project.currency || "INR"} ${result.extraction.project.budget.toLocaleString("en-IN")}` : "Budget not found"}
          {(result.extraction.project.deadline || result.extraction.project.end_date) ? ` · Deadline ${result.extraction.project.deadline || result.extraction.project.end_date}` : ""}
        </div>
        {(result.extraction.project.deliverables?.length ?? 0) > 0 && <ul style={s.deliverables}>
          {result.extraction.project.deliverables!.map((item, index) => <li key={`${item.title}-${index}`}>{item.title}{item.due_date ? ` (${item.due_date})` : ""}</li>)}
        </ul>}
      </div>}
      {result.summary && <p style={s.summary}>{result.summary}</p>}
      {result.actions && result.actions.length > 0 && <div style={s.actions}>{result.actions.map((action, index) => <span key={`${action.tool}-${index}`} style={{ ...s.action, color: action.success ? "#4ade80" : "#f87171" }}>{actionLabel(action)}</span>)}</div>}
      {result.client_id && <div style={s.links}><a href={`/clients?clientId=${encodeURIComponent(result.client_id)}`} style={s.link}>View client</a>{result.project_id && <a href={`/projects?projectId=${encodeURIComponent(result.project_id)}`} style={s.link}>View project</a>}</div>}
    </div>}
    {status === "failed" && <div><p style={s.error}>{error || "Agent encountered an error."}</p><button style={s.retryButton} onClick={triggerRun}>Retry</button></div>}
  </div>;
}

const s: Record<string, React.CSSProperties> = {
  card: { background: "#141414", border: "1px solid #2a2a2a", borderRadius: 10, padding: "18px 20px", marginTop: 12 },
  header: { display: "flex", alignItems: "center", gap: 12 }, title: { color: "#e8e3da", fontWeight: 700, marginRight: "auto" },
  status: { color: "#9e9688", fontFamily: "monospace", fontSize: 11 }, runButton: { background: "#e8d5b0", border: "none", borderRadius: 6, padding: "6px 14px", cursor: "pointer", fontWeight: 700 },
  muted: { color: "#9e9688", fontSize: 13 }, result: { display: "flex", flexDirection: "column", gap: 10, marginTop: 14 }, meta: { color: "#9e9688", fontSize: 12 }, summary: { color: "#d5d0c7", fontSize: 14, lineHeight: 1.6, margin: 0 },
  reviewNotice: { color: "#c7b98f", background: "#1d1a12", border: "1px solid #4b4124", borderRadius: 6, padding: "9px 11px", fontSize: 12, lineHeight: 1.5 },
  appliedNotice: { color: "#86efac", background: "#102016", border: "1px solid #225c35", borderRadius: 6, padding: "9px 11px", fontSize: 12, lineHeight: 1.5 },
  rejectedNotice: { color: "#fcd34d", background: "#231b0d", border: "1px solid #6b4f16", borderRadius: 6, padding: "9px 11px", fontSize: 12, lineHeight: 1.5 },
  extractedBlock: { border: "1px solid #2a2a2a", borderRadius: 7, padding: "9px 11px", background: "#101010" }, extractedTitle: { color: "#817b72", fontSize: 10, fontFamily: "monospace", textTransform: "uppercase", letterSpacing: "0.8px", marginBottom: 4 }, extractedValue: { color: "#e8e3da", fontSize: 13, fontWeight: 600 }, extractedMeta: { color: "#9e9688", fontSize: 11, marginTop: 3 }, deliverables: { color: "#b5afa5", fontSize: 12, margin: "8px 0 0", paddingLeft: 18, lineHeight: 1.6 },
  actions: { display: "flex", gap: 6, flexWrap: "wrap" }, action: { color: "#4ade80", fontFamily: "monospace", fontSize: 11, border: "1px solid #4ade8044", padding: "2px 7px", borderRadius: 4 },
  links: { display: "flex", gap: 14 }, link: { color: "#e8d5b0", fontSize: 13 }, error: { color: "#f87171", fontSize: 13 }, retryButton: { background: "none", border: "1px solid #2a2a2a", color: "#e8e3da", borderRadius: 6, padding: "5px 12px", cursor: "pointer" },
};
