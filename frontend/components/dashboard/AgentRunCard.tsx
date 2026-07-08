"use client";

import { useEffect, useRef, useState } from "react";
import { apiRequest, getErrorMessage } from "@/lib/api";

interface ToolCall {
  tool: string;
  success: boolean;
  output: Record<string, unknown>;
  error?: string;
}

interface RunResult {
  run_id: string;
  status: string;
  intent?: string;
  summary?: string;
  client_id?: string;
  project_id?: string;
  tools_run?: string[];
}

interface AgentRunCardProps {
  docId: string;
  token: string;
  autoRun?: boolean;
  onComplete?: () => void;
}

export function AgentRunCard({ docId, token, autoRun = false, onComplete }: AgentRunCardProps) {
  const [status, setStatus] = useState<"idle" | "running" | "completed" | "failed">("idle");
  const [result, setResult] = useState<RunResult | null>(null);
  const [streamMsg, setStreamMsg] = useState("");
  const didAutoRun = useRef(false);

  useEffect(() => {
    if (!autoRun || didAutoRun.current || !docId || !token) return;
    didAutoRun.current = true;
    triggerRun();
  }, [autoRun, docId, token]);

  async function triggerRun() {
    setStatus("running");
    setStreamMsg("Starting agent…");
    setResult(null);

    try {
      // Trigger the run
      const data = await apiRequest<RunResult>(`/agent/run/${docId}`, {
        method: "POST",
        token,
      });

      setResult(data);
      setStatus(data.status === "completed" ? "completed" : "failed");
      setStreamMsg("");
      if (data.status === "completed") onComplete?.();
    } catch (err: unknown) {
      setStatus("failed");
      setStreamMsg(getErrorMessage(err, "Agent run failed"));
    }
  }

  return (
    <div style={s.card}>
      <div style={s.header}>
        <span style={s.title}>🤖 Agent</span>
        {status === "idle" && (
          <button style={s.runBtn} onClick={triggerRun}>
            Run agent
          </button>
        )}
        {status === "running" && (
          <span style={s.pill("#60a5fa")}>Running…</span>
        )}
        {status === "completed" && (
          <span style={s.pill("#4ade80")}>Completed</span>
        )}
        {status === "failed" && (
          <span style={s.pill("#f87171")}>Failed</span>
        )}
      </div>

      {status === "running" && (
        <p style={s.muted}>{streamMsg}</p>
      )}

      {result && status === "completed" && (
        <div style={s.result}>
          {result.intent && (
            <div style={s.intent}>Intent: <strong>{result.intent.replace(/_/g, " ")}</strong></div>
          )}
          {result.summary && <p style={s.summary}>{result.summary}</p>}
          {result.tools_run && result.tools_run.length > 0 && (
            <div style={s.tools}>
              {result.tools_run.map((t) => (
                <span key={t} style={s.toolBadge}>✓ {t.replace(/_/g, " ")}</span>
              ))}
            </div>
          )}
          {result.client_id && (
            <div style={s.links}>
              <a href={`/clients?clientId=${encodeURIComponent(result.client_id)}`} style={s.link}>View client →</a>
              {result.project_id && (
                <a href={`/projects?projectId=${encodeURIComponent(result.project_id)}`} style={s.link}>View project →</a>
              )}
            </div>
          )}
        </div>
      )}

      {status === "failed" && (
        <div>
          <p style={{ ...s.muted, color: "#f87171" }}>{streamMsg || "Agent encountered an error."}</p>
          <button style={s.retryBtn} onClick={triggerRun}>Retry</button>
        </div>
      )}
    </div>
  );
}

const s: Record<string, any> = {
  card:     { background: "#141414", border: "1px solid #2a2a2a", borderRadius: 10, padding: "18px 20px", marginTop: 12 },
  header:   { display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 12 },
  title:    { fontSize: 14, fontWeight: 600, color: "#e8e3da" },
  runBtn:   { background: "#e8d5b0", color: "#0d0d0d", border: "none", borderRadius: 6, padding: "6px 14px", fontSize: 13, fontWeight: 600, cursor: "pointer" },
  retryBtn: { background: "none", border: "1px solid #2a2a2a", borderRadius: 6, padding: "5px 12px", color: "#9e9688", fontSize: 12, cursor: "pointer", marginTop: 8 },
  pill:     (color: string) => ({ fontSize: 11, fontFamily: "monospace", color, background: `${color}18`, border: `1px solid ${color}44`, borderRadius: 4, padding: "2px 8px" }),
  muted:    { fontSize: 13, color: "#6b6659", margin: 0 },
  result:   { display: "flex", flexDirection: "column", gap: 10 },
  intent:   { fontSize: 12, color: "#9e9688" },
  summary:  { fontSize: 14, color: "#b5afa5", lineHeight: 1.6, margin: 0 },
  tools:    { display: "flex", flexWrap: "wrap", gap: 6 },
  toolBadge:{ fontSize: 11, fontFamily: "monospace", background: "#4ade8010", border: "1px solid #4ade8033", borderRadius: 4, padding: "2px 8px", color: "#4ade80" },
  links:    { display: "flex", gap: 14 },
  link:     { fontSize: 13, color: "#e8d5b0", textDecoration: "none" },
};
