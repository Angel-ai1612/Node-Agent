"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AppNav } from "@/components/AppNav";
import { UploadZone } from "@/components/dashboard/UploadZone";
import { AgentRunCard } from "@/components/dashboard/AgentRunCard";
import { AgentRunHistory } from "@/components/dashboard/AgentRunHistory";
import { createClient } from "@/lib/supabase";
import { apiRequest } from "@/lib/api";

interface Document {
  id: string;
  filename: string;
  doc_type: string;
  status: string;
  created_at: string;
}

export default function DashboardPage() {
  const router = useRouter();
  const supabase = createClient();
  const [token, setToken] = useState("");
  const [email, setEmail] = useState("");
  const [docs, setDocs] = useState<Document[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [latestIndexedDocId, setLatestIndexedDocId] = useState("");
  const [historyVersion, setHistoryVersion] = useState(0);
  const [reviewedRun, setReviewedRun] = useState<{ runId: string; status: string } | null>(null);

  useEffect(() => {
    supabase.auth.getSession().then(({ data: { session } }) => {
      if (!session) { router.push("/auth/login"); return; }
      setToken(session.access_token);
      setEmail(session.user.email ?? "");
      fetchDocs(session.access_token);
    });
  }, []);

  async function fetchDocs(tok: string) {
    try {
      setError("");
      const data = await apiRequest<Document[]>("/documents/", { token: tok });
      setDocs(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load documents.");
    }
    setLoading(false);
  }

  async function signOut() {
    await supabase.auth.signOut();
    router.push("/auth/login");
  }

  return (
    <div style={s.page}>
      <AppNav
        active="dashboard"
        right={
          <>
          <span style={s.navEmail}>{email}</span>
          <button style={s.signOutBtn} onClick={signOut}>Sign out</button>
          </>
        }
      />

      <main style={s.main}>
        <div style={s.header}>
          <h1 style={s.h1}>Dashboard</h1>
          <p style={s.lead}>Drop a WhatsApp export or client PDF. The agent handles the rest.</p>
        </div>

        {token && (
          <UploadZone
            token={token}
            onComplete={(docId) => {
              setLatestIndexedDocId(docId);
              setDocs((prev) => [{
                id: docId, filename: "New document",
                doc_type: "unknown", status: "indexed",
                created_at: new Date().toISOString(),
              }, ...prev]);
            }}
          />
        )}

        {token && latestIndexedDocId && (
          <AgentRunCard
            key={latestIndexedDocId}
            docId={latestIndexedDocId}
            token={token}
            reviewedRun={reviewedRun}
            onComplete={() => { fetchDocs(token); setHistoryVersion((version) => version + 1); }}
          />
        )}

        {token && <AgentRunHistory token={token} refreshKey={historyVersion} onRunChanged={(runId, status) => setReviewedRun({ runId, status })} />}

        <div style={s.section}>
          <h2 style={s.sectionTitle}>Documents</h2>
          {error ? (
            <div style={s.errorBox}>{error}</div>
          ) : loading ? (
            <p style={s.muted}>Loading…</p>
          ) : docs.length === 0 ? (
            <p style={s.muted}>No documents yet. Upload one above.</p>
          ) : (
            <div style={s.docList}>
              {docs.map((doc) => (
                <div key={doc.id} style={s.docRow}>
                  <div style={s.docLeft}>
                    <span style={s.docIcon}>{doc.doc_type === "pdf" ? "📄" : "💬"}</span>
                    <div>
                      <div style={s.docName}>{doc.filename}</div>
                      <div style={s.docMeta}>{doc.doc_type} · {new Date(doc.created_at).toLocaleDateString()}</div>
                    </div>
                  </div>
                  <div style={s.docActions}>
                    {doc.status === "indexed" && (
                      <button style={s.agentButton} onClick={() => setLatestIndexedDocId(doc.id)}>
                        Run Agent
                      </button>
                    )}
                    <span style={{ ...s.statusBadge, ...statusColor(doc.status) }}>{doc.status}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </main>
    </div>
  );
}

function statusColor(status: string): React.CSSProperties {
  const map: Record<string, React.CSSProperties> = {
    indexed:    { color: "#4ade80", borderColor: "#4ade8044", background: "#4ade8010" },
    processing: { color: "#60a5fa", borderColor: "#60a5fa44", background: "#60a5fa10" },
    failed:     { color: "#f87171", borderColor: "#f8717144", background: "#f8717110" },
  };
  return map[status] ?? { color: "#9e9688", borderColor: "#2a2a2a", background: "#1c1c1c" };
}

const s: Record<string, React.CSSProperties> = {
  page:        { minHeight: "100vh", background: "#0d0d0d", fontFamily: "'DM Sans', system-ui, sans-serif" },
  nav:         { borderBottom: "1px solid #2a2a2a", background: "#141414", padding: "0 32px", height: 56, display: "flex", alignItems: "center", justifyContent: "space-between" },
  wordmark:    { fontFamily: "Georgia, serif", fontSize: 18, color: "#e8d5b0", letterSpacing: "-0.3px" },
  navLinks:    { display: "flex", gap: 24 },
  navLink:     { fontSize: 13, color: "#6b6659", textDecoration: "none" },
  navRight:    { display: "flex", alignItems: "center", gap: 16 },
  navEmail:    { fontSize: 13, color: "#6b6659" },
  signOutBtn:  { background: "none", border: "1px solid #2a2a2a", borderRadius: 6, padding: "5px 12px", color: "#9e9688", fontSize: 12, cursor: "pointer" },
  main:        { maxWidth: 720, margin: "0 auto", padding: "48px 24px" },
  header:      { marginBottom: 32 },
  h1:          { fontSize: 26, fontWeight: 600, color: "#e8e3da", letterSpacing: "-0.5px", marginBottom: 6 },
  lead:        { fontSize: 14, color: "#6b6659" },
  section:     { marginTop: 40 },
  sectionTitle:{ fontSize: 13, fontWeight: 600, color: "#9e9688", textTransform: "uppercase", letterSpacing: "1px", marginBottom: 16 },
  muted:       { fontSize: 14, color: "#6b6659" },
  errorBox:    { border: "1px solid #f8717133", background: "#f8717114", color: "#fca5a5", borderRadius: 8, padding: "12px 14px", fontSize: 13, lineHeight: 1.5 },
  docList:     { display: "flex", flexDirection: "column", gap: 1, background: "#2a2a2a", borderRadius: 10, overflow: "hidden", border: "1px solid #2a2a2a" },
  docRow:      { background: "#141414", padding: "14px 18px", display: "flex", alignItems: "center", justifyContent: "space-between" },
  docLeft:     { display: "flex", alignItems: "center", gap: 12 },
  docIcon:     { fontSize: 20 },
  docName:     { fontSize: 14, color: "#e8e3da", fontWeight: 500 },
  docMeta:     { fontSize: 12, color: "#6b6659", marginTop: 2 },
  docActions:  { display: "flex", alignItems: "center", gap: 9 },
  agentButton: { background: "none", border: "1px solid #3a3a3a", borderRadius: 6, color: "#e8d5b0", padding: "5px 9px", fontSize: 11, cursor: "pointer" },
  statusBadge: { fontSize: 11, fontFamily: "'DM Mono', monospace", padding: "3px 8px", borderRadius: 4, border: "1px solid" },
};
