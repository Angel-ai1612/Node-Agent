"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { AppNav } from "@/components/AppNav";
import { createClient } from "@/lib/supabase";
import { apiRequest, getErrorMessage } from "@/lib/api";

interface Relation { name?: string; company?: string | null; title?: string; currency?: string; phone?: string | null; }
interface InvoiceListItem {
  id: string; invoice_number: string; status: string; subtotal: number; gst_rate: number; gst_amount: number; total: number;
  due_date: string | null; pdf_url: string | null; created_at: string; clients: Relation | Relation[] | null; projects: Relation | Relation[] | null;
}
interface InvoiceItem { id?: string; description: string; quantity: number; unit_price: number; amount?: number; }
interface InvoiceDetail extends InvoiceListItem {
  invoice_items: InvoiceItem[]; project_title?: string | null; currency?: string; tax_mode?: string; gst_warning?: string | null;
}
interface WhatsAppPreview { message: string; url: string | null; phone_available: boolean; }

export default function InvoicesPage() {
  const router = useRouter();
  const supabase = createClient();
  const [invoices, setInvoices] = useState<InvoiceListItem[]>([]);
  const [selected, setSelected] = useState<InvoiceDetail | null>(null);
  const [token, setToken] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    supabase.auth.getSession().then(({ data: { session } }) => {
      if (!session) { router.push("/auth/login"); return; }
      setToken(session.access_token);
      void loadInvoices(session.access_token);
    });
  }, []);

  async function loadInvoices(authToken = token) {
    try {
      setError(""); setLoading(true);
      const list = await apiRequest<InvoiceListItem[]>("/invoices/", { token: authToken });
      setInvoices(list);
      const requested = typeof window !== "undefined" ? new URLSearchParams(window.location.search).get("invoiceId") : null;
      if (requested) await openInvoice(requested, authToken);
    } catch (err: unknown) {
      setError(getErrorMessage(err, "Could not load invoices."));
    } finally {
      setLoading(false);
    }
  }

  async function openInvoice(id: string, authToken = token) {
    try {
      setError("");
      setSelected(await apiRequest<InvoiceDetail>(`/invoices/${id}`, { token: authToken }));
    } catch (err: unknown) {
      setError(getErrorMessage(err, "Could not load the invoice draft."));
    }
  }

  function handleUpdated(invoice: InvoiceDetail) {
    setSelected(invoice);
    setInvoices((current) => current.map((item) => item.id === invoice.id ? { ...item, ...invoice } : item));
  }

  return <div style={s.page}>
    <AppNav active="invoices" />
    <main style={s.main}>
      <div style={s.header}><div><h1 style={s.h1}>Invoices</h1><p style={s.lead}>Review every amount and tax choice before sending.</p></div><button style={s.secondaryButton} onClick={() => loadInvoices()} disabled={loading}>{loading ? "Refreshing..." : "Refresh"}</button></div>
      {error && <div style={s.errorBox}>{error}</div>}
      {loading && invoices.length === 0 ? <p style={s.muted}>Loading...</p> : invoices.length === 0 ? <div style={s.empty}>No invoices yet. Approve an Agent extraction, then create its invoice draft.</div> : <div style={s.list}>
        {invoices.map((invoice) => {
          const client = relation(invoice.clients); const project = relation(invoice.projects);
          return <button key={invoice.id} style={{ ...s.card, ...(selected?.id === invoice.id ? s.cardActive : {}) }} onClick={() => openInvoice(invoice.id)}>
            <span><strong style={s.number}>{invoice.invoice_number}</strong><span style={s.meta}>{client?.name || "Client"} · {project?.title || "Project"}</span></span>
            <span style={s.amount}>{project?.currency || "INR"} {Number(invoice.total).toLocaleString("en-IN")}</span>
            <span style={{ ...s.badge, ...statusColor(invoice.status) }}>{invoice.status}</span>
          </button>;
        })}
      </div>}
      {selected && <InvoiceEditor invoice={selected} token={token} onUpdated={handleUpdated} />}
    </main>
  </div>;
}

function InvoiceEditor({ invoice, token, onUpdated }: { invoice: InvoiceDetail; token: string; onUpdated: (invoice: InvoiceDetail) => void }) {
  const [items, setItems] = useState<InvoiceItem[]>(invoice.invoice_items);
  const [status, setStatus] = useState(invoice.status);
  const [dueDate, setDueDate] = useState(invoice.due_date || "");
  const [gstRate, setGstRate] = useState(Number(invoice.gst_rate || 0));
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [whatsapp, setWhatsapp] = useState<WhatsAppPreview | null>(null);
  const [pdfOpenUrl, setPdfOpenUrl] = useState("");

  useEffect(() => {
    setItems(invoice.invoice_items); setStatus(invoice.status); setDueDate(invoice.due_date || ""); setGstRate(Number(invoice.gst_rate || 0));
    setWhatsapp(null); setPdfOpenUrl(invoice.pdf_url?.startsWith("http") ? invoice.pdf_url : ""); setError(""); setMessage("");
  }, [invoice.id]);

  const totals = useMemo(() => {
    const subtotal = items.reduce((sum, item) => sum + Number(item.quantity || 0) * Number(item.unit_price || 0), 0);
    const tax = subtotal * gstRate / 100;
    return { subtotal, tax, total: subtotal + tax };
  }, [items, gstRate]);

  function updateItem(index: number, patch: Partial<InvoiceItem>) { setItems((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, ...patch } : item)); }
  function removeItem(index: number) { if (items.length > 1) setItems((current) => current.filter((_item, itemIndex) => itemIndex !== index)); }

  async function save() {
    setBusy("save"); setError(""); setMessage("");
    try {
      const updated = await apiRequest<InvoiceDetail>(`/invoices/${invoice.id}`, {
        method: "PATCH", token, headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status, due_date: dueDate || null, gst_rate: gstRate, items }),
      });
      onUpdated(updated); setMessage("Invoice draft saved.");
    } catch (err: unknown) { setError(getErrorMessage(err, "Invoice generation failed while saving.")); }
    finally { setBusy(""); }
  }

  async function createWhatsAppPreview() {
    setBusy("whatsapp"); setError(""); setMessage("");
    try {
      const preview = await apiRequest<WhatsAppPreview>(`/invoices/${invoice.id}/whatsapp-link`, { method: "POST", token });
      setWhatsapp(preview); setMessage(preview.url ? "WhatsApp preview ready. Nothing has been sent." : "Message ready. Add a valid client phone number to enable WhatsApp.");
    } catch (err: unknown) { setError(getErrorMessage(err, "Could not generate WhatsApp message.")); }
    finally { setBusy(""); }
  }

  async function copyMessage() {
    if (!whatsapp) return;
    try { await navigator.clipboard.writeText(whatsapp.message); setMessage("Message copied."); }
    catch { setError("Could not copy automatically. Select the message and copy it manually."); }
  }

  async function generatePdf() {
    setBusy("pdf"); setError(""); setMessage("");
    try {
      const result = await apiRequest<{ pdf_url: string }>(`/invoices/${invoice.id}/pdf`, { method: "POST", token });
      setPdfOpenUrl(result.pdf_url); onUpdated({ ...invoice, pdf_url: "stored" }); setMessage("PDF generated and stored securely.");
    } catch (err: unknown) { setError(getErrorMessage(err, "PDF generation failed.")); }
    finally { setBusy(""); }
  }

  async function getPdfLink() {
    setBusy("pdf-link"); setError("");
    try {
      const result = await apiRequest<{ pdf_url: string }>(`/invoices/${invoice.id}/pdf-link`, { token });
      setPdfOpenUrl(result.pdf_url); setMessage("Secure PDF link ready for one hour.");
    } catch (err: unknown) { setError(getErrorMessage(err, "Could not open the stored PDF.")); }
    finally { setBusy(""); }
  }

  return <section style={s.editor}>
    <div style={s.editorHeader}><div><span style={s.kicker}>Invoice draft</span><h2 style={s.h2}>{invoice.invoice_number}</h2></div><span style={{ ...s.badge, ...statusColor(status) }}>{status}</span></div>
    {invoice.gst_warning && gstRate > 0 && <div style={s.warning}>{invoice.gst_warning}</div>}
    <div style={s.formGrid}>
      <label style={s.field}><span style={s.label}>Status</span><select style={s.input} value={status} onChange={(event) => setStatus(event.target.value)}><option value="draft">Draft</option><option value="sent">Sent</option><option value="paid">Paid</option><option value="cancelled">Cancelled</option></select></label>
      <label style={s.field}><span style={s.label}>Due date</span><input style={s.input} type="date" value={dueDate} onChange={(event) => setDueDate(event.target.value)} /></label>
      <label style={s.field}><span style={s.label}>Tax mode</span><select style={s.input} value={gstRate > 0 ? "18" : "0"} onChange={(event) => setGstRate(Number(event.target.value))}><option value="0">No GST</option><option value="18">GST · 18%</option></select></label>
    </div>
    <div style={s.itemsHeader}><span style={s.label}>Line items</span><button style={s.textButton} onClick={() => setItems((current) => [...current, { description: "", quantity: 1, unit_price: 0 }])}>+ Add item</button></div>
    <div style={s.items}>{items.map((item, index) => <div key={item.id || `new-${index}`} style={s.itemRow}>
      <input aria-label={`Item ${index + 1} description`} style={{ ...s.input, flex: "1 1 260px" }} value={item.description} onChange={(event) => updateItem(index, { description: event.target.value })} placeholder="Description" />
      <input aria-label={`Item ${index + 1} quantity`} style={s.smallInput} type="number" min="0.01" step="0.01" value={item.quantity} onChange={(event) => updateItem(index, { quantity: Number(event.target.value) })} />
      <input aria-label={`Item ${index + 1} price`} style={s.priceInput} type="number" min="0" step="0.01" value={item.unit_price} onChange={(event) => updateItem(index, { unit_price: Number(event.target.value) })} />
      <span style={s.itemAmount}>{invoice.currency || "INR"} {(Number(item.quantity || 0) * Number(item.unit_price || 0)).toLocaleString("en-IN")}</span>
      <button aria-label={`Remove item ${index + 1}`} style={s.removeButton} disabled={items.length === 1} onClick={() => removeItem(index)}>×</button>
    </div>)}</div>
    <div style={s.totals}><div><span>Subtotal</span><strong>{invoice.currency || "INR"} {totals.subtotal.toLocaleString("en-IN", { maximumFractionDigits: 2 })}</strong></div>{gstRate > 0 && <div><span>GST ({gstRate}%)</span><strong>{invoice.currency || "INR"} {totals.tax.toLocaleString("en-IN", { maximumFractionDigits: 2 })}</strong></div>}<div style={s.totalRow}><span>Total</span><strong>{invoice.currency || "INR"} {totals.total.toLocaleString("en-IN", { maximumFractionDigits: 2 })}</strong></div></div>
    <div style={s.buttons}><button style={s.primaryButton} disabled={Boolean(busy)} onClick={save}>{busy === "save" ? "Saving..." : "Save draft"}</button><button style={s.secondaryButton} disabled={Boolean(busy)} onClick={createWhatsAppPreview}>{busy === "whatsapp" ? "Preparing..." : "WhatsApp preview"}</button><button style={s.secondaryButton} disabled={Boolean(busy)} onClick={generatePdf}>{busy === "pdf" ? "Generating..." : "Generate PDF"}</button>{invoice.pdf_url && !pdfOpenUrl && <button style={s.secondaryButton} disabled={Boolean(busy)} onClick={getPdfLink}>{busy === "pdf-link" ? "Preparing..." : "Get PDF link"}</button>}{pdfOpenUrl && <a style={s.linkButton} href={pdfOpenUrl} target="_blank" rel="noreferrer">Open PDF</a>}</div>
    {whatsapp && <div style={s.whatsappBox}><span style={s.label}>Message preview · not sent</span><pre style={s.messagePreview}>{whatsapp.message}</pre><div style={s.buttons}><button style={s.secondaryButton} onClick={copyMessage}>Copy message</button>{whatsapp.url && <a style={s.whatsappButton} href={whatsapp.url} target="_blank" rel="noreferrer">Open WhatsApp</a>}</div></div>}
    {message && <p style={s.success}>{message}</p>}{error && <p style={s.inlineError}>{error}</p>}
  </section>;
}

function relation(value: Relation | Relation[] | null | undefined): Relation | null { return Array.isArray(value) ? value[0] || null : value || null; }
function statusColor(status: string): React.CSSProperties { const map: Record<string, React.CSSProperties> = { draft: { color: "#c7b98f", borderColor: "#5a4d2c", background: "#211d13" }, sent: { color: "#60a5fa", borderColor: "#315a85", background: "#101b29" }, paid: { color: "#4ade80", borderColor: "#225c35", background: "#102016" }, cancelled: { color: "#f87171", borderColor: "#7f1d1d", background: "#281111" }, overdue: { color: "#f87171", borderColor: "#7f1d1d", background: "#281111" } }; return map[status] || map.draft; }

const s: Record<string, React.CSSProperties> = {
  page: { minHeight: "100vh", background: "#0d0d0d", color: "#e8e3da", fontFamily: "'DM Sans', system-ui, sans-serif" }, main: { maxWidth: 920, margin: "0 auto", padding: "48px 24px 80px" }, header: { display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16, flexWrap: "wrap", marginBottom: 24 }, h1: { fontSize: 26, margin: 0 }, lead: { color: "#777064", fontSize: 13, margin: "6px 0 0" }, h2: { fontSize: 18, margin: "4px 0 0" }, kicker: { color: "#817b72", fontSize: 10, fontFamily: "monospace", textTransform: "uppercase", letterSpacing: "1px" },
  list: { display: "flex", flexDirection: "column", gap: 8 }, card: { width: "100%", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 16, flexWrap: "wrap", border: "1px solid #292929", borderRadius: 8, background: "#141414", padding: "13px 15px", textAlign: "left", cursor: "pointer" }, cardActive: { borderColor: "#7c6844", background: "#18150f" }, number: { display: "block", color: "#e8d5b0", fontFamily: "monospace", fontSize: 13 }, meta: { display: "block", color: "#777064", fontSize: 11, marginTop: 4 }, amount: { color: "#d5d0c7", fontSize: 13, marginLeft: "auto" }, badge: { border: "1px solid", borderRadius: 4, padding: "3px 7px", fontFamily: "monospace", fontSize: 10, textTransform: "uppercase" }, empty: { border: "1px dashed #34302a", borderRadius: 9, padding: 24, color: "#777064", fontSize: 13, textAlign: "center" }, muted: { color: "#777064" }, errorBox: { background: "#271111", border: "1px solid #7f1d1d", borderRadius: 7, color: "#fca5a5", padding: 11, marginBottom: 16, fontSize: 12 },
  editor: { marginTop: 24, border: "1px solid #2d2d2d", borderRadius: 10, background: "#111", padding: 18 }, editorHeader: { display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, marginBottom: 14 }, warning: { color: "#fbbf24", border: "1px solid #6b4f16", background: "#231b0d", borderRadius: 6, padding: 9, fontSize: 12, lineHeight: 1.5, marginBottom: 12 }, formGrid: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 10 }, field: { display: "block" }, label: { display: "block", color: "#817b72", fontFamily: "monospace", fontSize: 10, textTransform: "uppercase", marginBottom: 4 }, input: { width: "100%", boxSizing: "border-box", border: "1px solid #363636", borderRadius: 5, background: "#171717", color: "#e8e3da", padding: "8px 9px", fontSize: 12 },
  itemsHeader: { display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 18 }, items: { display: "flex", flexDirection: "column", gap: 7 }, itemRow: { display: "flex", alignItems: "center", gap: 7, flexWrap: "wrap" }, smallInput: { width: 72, border: "1px solid #363636", borderRadius: 5, background: "#171717", color: "#e8e3da", padding: "8px 7px" }, priceInput: { width: 110, border: "1px solid #363636", borderRadius: 5, background: "#171717", color: "#e8e3da", padding: "8px 7px" }, itemAmount: { minWidth: 115, color: "#aaa398", textAlign: "right", fontSize: 12 }, removeButton: { border: 0, background: "transparent", color: "#f87171", fontSize: 18, cursor: "pointer" }, textButton: { border: 0, background: "transparent", color: "#e8d5b0", cursor: "pointer", fontSize: 12 },
  totals: { maxWidth: 330, margin: "18px 0 18px auto", color: "#9e9688", fontSize: 12 }, totalRow: { borderTop: "1px solid #363636", marginTop: 7, paddingTop: 7, color: "#e8e3da", fontSize: 14 }, buttons: { display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }, primaryButton: { border: 0, borderRadius: 6, background: "#e8d5b0", color: "#17130d", padding: "8px 13px", cursor: "pointer", fontWeight: 700 }, secondaryButton: { border: "1px solid #3a3a3a", borderRadius: 6, background: "#191919", color: "#d5d0c7", padding: "7px 12px", cursor: "pointer" }, linkButton: { border: "1px solid #5a4d2c", borderRadius: 6, color: "#e8d5b0", padding: "7px 12px", textDecoration: "none", fontSize: 12 }, whatsappButton: { borderRadius: 6, background: "#22c55e", color: "#07150c", padding: "7px 12px", textDecoration: "none", fontSize: 12, fontWeight: 700 },
  whatsappBox: { marginTop: 16, border: "1px solid #2e3d32", borderRadius: 7, background: "#101813", padding: 12 }, messagePreview: { margin: "6px 0 12px", whiteSpace: "pre-wrap", color: "#c9d5cc", fontFamily: "inherit", fontSize: 12, lineHeight: 1.6 }, success: { color: "#4ade80", fontSize: 12 }, inlineError: { color: "#f87171", fontSize: 12, lineHeight: 1.5 },
};
