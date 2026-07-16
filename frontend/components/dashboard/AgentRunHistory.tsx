"use client";

import { useEffect, useState } from "react";
import { apiRequest, getErrorMessage } from "@/lib/api";

interface Deliverable { title: string; description?: string | null; due_date?: string | null; }
interface Extraction {
  client?: { name?: string | null; company?: string | null; email?: string | null; phone?: string | null; address?: string | null; gst_details?: string | null } | null;
  project?: { title?: string | null; scope_summary?: string | null; budget?: number | null; currency?: string; payment_terms?: string | null; deadline?: string | null; start_date?: string | null; end_date?: string | null; deliverables?: Deliverable[] } | null;
  confidence?: number;
  needs_human_review?: boolean;
  raw_notes?: string | null;
}
interface Action { tool: string; success: boolean; output?: Record<string, unknown>; error?: string | null; }
interface InvoiceDraftSummary { id: string; invoice_number: string; total: number; currency?: string; gst_warning?: string | null; draft_action?: string; }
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

export function AgentRunHistory({ token, refreshKey, onRunChanged }: { token: string; refreshKey: number; onRunChanged?: (runId: string, status: string) => void }) {
  const [runs, setRuns] = useState<AgentRun[]>([]);
  const [selected, setSelected] = useState<AgentRun | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!token) return;
    void loadRuns();
  }, [token, refreshKey]);

  async function loadRuns() {
    try {
      setError("");
      setRuns(await apiRequest<AgentRun[]>("/agent/runs", { token }));
    } catch (err: unknown) {
      setError(getErrorMessage(err, "Could not load agent history."));
    }
  }

  async function openRun(runId: string) {
    try {
      setError("");
      const run = await apiRequest<AgentRun>(`/agent/runs/${runId}`, { token });
      setSelected(run);
      onRunChanged?.(run.id, run.status);
    } catch (err: unknown) {
      setError(getErrorMessage(err, "Could not load agent run details."));
    }
  }

  function handleChanged(run: AgentRun) {
    setSelected(run);
    setRuns((current) => current.map((item) => item.id === run.id ? { ...item, ...run } : item));
    onRunChanged?.(run.id, run.status);
  }

  return <div style={s.section}>
    <h2 style={s.title}>Agent history</h2>
    {error && <div style={s.error}>{error}</div>}
    {runs.length === 0 ? <p style={s.muted}>No agent runs yet.</p> : <div style={s.list}>
      {runs.map((run) => <button key={run.id} style={s.row} onClick={() => openRun(run.id)}>
        <span><strong style={s.filename}>{run.document_filename || "Document"}</strong><span style={s.rowMeta}>{run.intent?.replace(/_/g, " ") || "unclassified"} · {new Date(run.created_at).toLocaleString()}</span></span>
        <span style={{ ...s.status, color: statusColor(run.status) }}>{run.status.replace(/_/g, " ")}</span>
      </button>)}
    </div>}
    {selected && <RunDetails run={selected} token={token} onChanged={handleChanged} />}
  </div>;
}

function RunDetails({ run, token, onChanged }: { run: AgentRun; token: string; onChanged: (run: AgentRun) => void }) {
  const [draft, setDraft] = useState(() => extractionToDraft(run.extraction));
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [invoiceDraft, setInvoiceDraft] = useState<InvoiceDraftSummary | null>(null);

  useEffect(() => setDraft(extractionToDraft(run.extraction)), [run.id, run.extraction]);

  const client = run.extraction?.client;
  const project = run.extraction?.project;
  const canReview = run.status === "pending_review";

  async function reviewAction(action: "save" | "approve" | "reject") {
    setBusy(action); setError(""); setMessage("");
    try {
      let updated: AgentRun;
      if (action === "save") {
        updated = await apiRequest<AgentRun>(`/agent/runs/${run.id}/extraction`, {
          method: "PATCH", token, headers: { "Content-Type": "application/json" }, body: JSON.stringify(draftToExtraction(draft, run)),
        });
        setMessage("Edits saved. No records have been changed yet.");
      } else {
        updated = await apiRequest<AgentRun>(`/agent/runs/${run.id}/${action}`, { method: "POST", token });
        setMessage(action === "approve" ? "Reviewed changes applied." : "Extraction rejected. No changes were applied.");
      }
      onChanged(updated);
    } catch (err: unknown) {
      setError(getErrorMessage(err, `Could not ${action} this run.`));
    } finally {
      setBusy("");
    }
  }

  async function draftInvoice() {
    setBusy("invoice"); setError(""); setMessage("");
    try {
      const invoice = await apiRequest<InvoiceDraftSummary>(`/agent/runs/${run.id}/draft-invoice`, { method: "POST", token });
      setInvoiceDraft(invoice);
      setMessage(invoice.draft_action === "reused" ? "Existing project draft reopened." : "Invoice draft created. Review it before sending.");
    } catch (err: unknown) {
      setError(getErrorMessage(err, "Invoice generation failed."));
    } finally {
      setBusy("");
    }
  }

  return <div style={s.details}>
    <div style={s.detailHeader}><strong>Run details</strong><span>{Math.round((run.confidence || 0) * 100)}% confidence{run.needs_human_review ? " · review required" : ""}</span></div>
    {canReview ? <>
      <div style={s.notice}>Review and edit the proposed records below. Nothing is written until you choose Approve & apply.</div>
      <div style={s.formGrid}>
        <Input label="Client name" value={draft.clientName} onChange={(value) => setDraft({ ...draft, clientName: value })} />
        <Input label="Company" value={draft.company} onChange={(value) => setDraft({ ...draft, company: value })} />
        <Input label="Email" value={draft.email} onChange={(value) => setDraft({ ...draft, email: value })} />
        <Input label="Phone" value={draft.phone} onChange={(value) => setDraft({ ...draft, phone: value })} />
        <Input label="Project title" value={draft.projectTitle} onChange={(value) => setDraft({ ...draft, projectTitle: value })} />
        <Input label="Budget" value={draft.budget} type="number" onChange={(value) => setDraft({ ...draft, budget: value })} />
        <Input label="Currency" value={draft.currency} onChange={(value) => setDraft({ ...draft, currency: value })} />
        <Input label="Deadline (YYYY-MM-DD)" value={draft.deadline} onChange={(value) => setDraft({ ...draft, deadline: value })} />
      </div>
      <label style={s.field}><span style={s.label}>Payment terms</span><textarea style={s.textarea} value={draft.paymentTerms} onChange={(event) => setDraft({ ...draft, paymentTerms: event.target.value })} /></label>
      <label style={s.field}><span style={s.label}>Deliverables (one per line: title | due date | description)</span><textarea style={{ ...s.textarea, minHeight: 110 }} value={draft.deliverables} onChange={(event) => setDraft({ ...draft, deliverables: event.target.value })} /></label>
      <div style={s.preview}><span style={s.label}>Exact write preview</span><div>{draft.clientName.trim() ? `Client: ${draft.clientName.trim()}` : "No client record"}</div><div>{draft.projectTitle.trim() ? `Project: ${draft.projectTitle.trim()} · ${parseDeliverables(draft.deliverables).length} deliverables` : "No project record"}</div></div>
      <div style={s.reviewButtons}>
        <button style={s.secondaryButton} disabled={Boolean(busy)} onClick={() => reviewAction("save")}>{busy === "save" ? "Saving..." : "Save edits"}</button>
        <button style={s.approveButton} disabled={Boolean(busy)} onClick={() => reviewAction("approve")}>{busy === "approve" ? "Applying..." : "Approve & apply"}</button>
        <button style={s.rejectButton} disabled={Boolean(busy)} onClick={() => reviewAction("reject")}>{busy === "reject" ? "Rejecting..." : "Reject"}</button>
      </div>
    </> : <>
      <div style={s.grid}>
        <Detail label="Client" value={[client?.name, client?.company].filter(Boolean).join(" · ") || "Not extracted"} />
        <Detail label="Project" value={project?.title || "Not extracted"} />
        <Detail label="Budget" value={project?.budget != null ? `${project.currency || "INR"} ${project.budget.toLocaleString("en-IN")}` : "Not extracted"} />
        <Detail label="Deadline" value={project?.deadline || project?.end_date || "Not extracted"} />
      </div>
      {(project?.deliverables?.length || 0) > 0 && <div style={s.block}><span style={s.label}>Deliverables</span><ul style={s.items}>{project!.deliverables!.map((item, index) => <li key={`${item.title}-${index}`}>{item.title}{item.due_date ? ` · ${item.due_date}` : ""}</li>)}</ul></div>}
    </>}
    <div style={s.block}><span style={s.label}>Actions</span><div style={s.actions}>{(run.actions || []).length ? run.actions!.map((action, index) => <span key={`${action.tool}-${index}`} style={{ ...s.action, color: action.success ? "#4ade80" : "#f87171" }}>{historyActionLabel(action)}</span>) : <span style={s.muted}>No writes performed.</span>}</div></div>
    {run.status === "applied" && <div style={s.invoiceBox}>
      <div><span style={s.label}>Invoice</span><div style={s.value}>Create an editable draft from this approved project. It will not be marked sent.</div></div>
      <button style={s.approveButton} disabled={Boolean(busy)} onClick={draftInvoice}>{busy === "invoice" ? "Drafting..." : invoiceDraft ? "Refresh draft" : "Draft invoice"}</button>
      {invoiceDraft && <div style={s.invoiceResult}>
        <strong>{invoiceDraft.invoice_number}</strong><span>{invoiceDraft.currency || "INR"} {Number(invoiceDraft.total).toLocaleString("en-IN")}</span>
        {invoiceDraft.gst_warning && <span style={s.warning}>{invoiceDraft.gst_warning}</span>}
        <a href={`/invoices?invoiceId=${encodeURIComponent(invoiceDraft.id)}`} style={s.link}>Review invoice →</a>
      </div>}
    </div>}
    {run.summary && <p style={s.summary}>{run.summary}</p>}
    {message && <p style={s.success}>{message}</p>}
    {(error || run.error) && <p style={s.error}>{error || run.error}</p>}
  </div>;
}

interface Draft { clientName: string; company: string; email: string; phone: string; projectTitle: string; budget: string; currency: string; deadline: string; paymentTerms: string; deliverables: string; }

function extractionToDraft(extraction?: Extraction | null): Draft {
  const client = extraction?.client;
  const project = extraction?.project;
  return {
    clientName: client?.name || "", company: client?.company || "", email: client?.email || "", phone: client?.phone || "",
    projectTitle: project?.title || "", budget: project?.budget != null ? String(project.budget) : "", currency: project?.currency || "INR",
    deadline: project?.end_date || project?.deadline || "", paymentTerms: project?.payment_terms || "",
    deliverables: (project?.deliverables || []).map((item) => [item.title, item.due_date || "", item.description || ""].join(" | ")).join("\n"),
  };
}

function draftToExtraction(draft: Draft, run: AgentRun): Extraction {
  return {
    client: draft.clientName.trim() ? { name: draft.clientName.trim(), company: emptyToNull(draft.company), email: emptyToNull(draft.email), phone: emptyToNull(draft.phone) } : null,
    project: draft.projectTitle.trim() ? {
      title: draft.projectTitle.trim(), budget: draft.budget ? Number(draft.budget) : null, currency: draft.currency.trim() || "INR",
      payment_terms: emptyToNull(draft.paymentTerms), deadline: emptyToNull(draft.deadline), end_date: emptyToNull(draft.deadline), deliverables: parseDeliverables(draft.deliverables),
    } : null,
    confidence: run.extraction?.confidence ?? run.confidence ?? 0,
    needs_human_review: false,
    raw_notes: run.extraction?.raw_notes || null,
  };
}

function parseDeliverables(value: string): Deliverable[] {
  return value.split("\n").map((line) => line.trim()).filter(Boolean).map((line) => {
    const [title, dueDate, description] = line.split("|").map((part) => part.trim());
    return { title, due_date: emptyToNull(dueDate), description: emptyToNull(description) };
  }).filter((item) => Boolean(item.title));
}

function emptyToNull(value?: string): string | null { return value?.trim() || null; }
function statusColor(status: string): string { return status === "applied" ? "#4ade80" : status === "failed" ? "#f87171" : status === "rejected" ? "#fbbf24" : "#60a5fa"; }

function historyActionLabel(action: Action): string {
  const name = action.tool.replace(/_/g, " ");
  if (!action.success) return `${name}: failed`;
  if (action.tool === "create_deliverables") {
    const inserted = Number(action.output?.inserted ?? 0);
    const skipped = Number(action.output?.skipped ?? 0);
    return `${inserted} deliverables added${skipped ? ` · ${skipped} reused` : ""}`;
  }
  const outcome = typeof action.output?.action === "string" ? action.output.action : "completed";
  return `${name}: ${outcome}`;
}

function Input({ label, value, type = "text", onChange }: { label: string; value: string; type?: string; onChange: (value: string) => void }) {
  return <label style={s.field}><span style={s.label}>{label}</span><input style={s.input} type={type} value={value} onChange={(event) => onChange(event.target.value)} /></label>;
}
function Detail({ label, value }: { label: string; value: string }) { return <div><span style={s.label}>{label}</span><div style={s.value}>{value}</div></div>; }

const s: Record<string, React.CSSProperties> = {
  section: { marginTop: 40 }, title: { fontSize: 13, fontWeight: 600, color: "#9e9688", textTransform: "uppercase", letterSpacing: "1px", marginBottom: 16 },
  list: { border: "1px solid #2a2a2a", borderRadius: 10, overflow: "hidden" }, row: { width: "100%", border: 0, borderTop: "1px solid #242424", background: "#141414", padding: "12px 16px", display: "flex", justifyContent: "space-between", alignItems: "center", textAlign: "left", cursor: "pointer" },
  filename: { display: "block", color: "#e8e3da", fontSize: 13 }, rowMeta: { display: "block", color: "#6b6659", fontSize: 11, marginTop: 3 }, status: { fontSize: 11, fontFamily: "monospace" },
  details: { marginTop: 12, border: "1px solid #2a2a2a", borderRadius: 10, background: "#101010", padding: 16 }, detailHeader: { display: "flex", justifyContent: "space-between", color: "#b5afa5", fontSize: 12, marginBottom: 14 }, grid: { display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }, formGrid: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 10 },
  notice: { color: "#c7b98f", background: "#1d1a12", border: "1px solid #4b4124", borderRadius: 6, padding: "9px 11px", fontSize: 12, lineHeight: 1.5, marginBottom: 12 }, field: { display: "block", marginTop: 8 }, label: { display: "block", color: "#6b6659", fontSize: 10, fontFamily: "monospace", textTransform: "uppercase", marginBottom: 4 }, input: { width: "100%", boxSizing: "border-box", border: "1px solid #343434", borderRadius: 5, background: "#151515", color: "#e8e3da", padding: "8px 9px", fontSize: 12 }, textarea: { width: "100%", minHeight: 62, boxSizing: "border-box", resize: "vertical", border: "1px solid #343434", borderRadius: 5, background: "#151515", color: "#e8e3da", padding: "8px 9px", fontSize: 12, lineHeight: 1.5 },
  preview: { border: "1px dashed #4b4124", borderRadius: 6, color: "#b5afa5", padding: 10, marginTop: 12, fontSize: 12, lineHeight: 1.6 }, reviewButtons: { display: "flex", gap: 8, flexWrap: "wrap", marginTop: 12 }, secondaryButton: { border: "1px solid #3b3b3b", borderRadius: 6, background: "#1b1b1b", color: "#e8e3da", padding: "7px 12px", cursor: "pointer" }, approveButton: { border: 0, borderRadius: 6, background: "#e8d5b0", color: "#17130d", padding: "7px 12px", cursor: "pointer", fontWeight: 700 }, rejectButton: { border: "1px solid #7f1d1d", borderRadius: 6, background: "transparent", color: "#fca5a5", padding: "7px 12px", cursor: "pointer" },
  invoiceBox: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, flexWrap: "wrap", marginTop: 14, padding: 12, border: "1px solid #3b3425", borderRadius: 7, background: "#17150f" }, invoiceResult: { width: "100%", display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap", color: "#d5d0c7", fontSize: 12 }, warning: { width: "100%", color: "#fbbf24", lineHeight: 1.5 }, link: { color: "#e8d5b0", textDecoration: "none", fontWeight: 600 },
  value: { color: "#d5d0c7", fontSize: 12 }, block: { marginTop: 14 }, items: { color: "#b5afa5", fontSize: 12, margin: "5px 0 0", paddingLeft: 18, lineHeight: 1.6 }, actions: { display: "flex", gap: 6, flexWrap: "wrap" }, action: { border: "1px solid #2a2a2a", borderRadius: 4, padding: "2px 6px", fontSize: 10, fontFamily: "monospace" },
  summary: { color: "#b5afa5", fontSize: 12, lineHeight: 1.55, margin: "14px 0 0" }, success: { color: "#4ade80", fontSize: 12 }, muted: { color: "#6b6659", fontSize: 12 }, error: { color: "#f87171", fontSize: 12, lineHeight: 1.5 },
};
