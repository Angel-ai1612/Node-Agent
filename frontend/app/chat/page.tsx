"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { AppNav } from "@/components/AppNav";
import { createClient } from "@/lib/supabase";
import { apiRequest, getErrorMessage } from "@/lib/api";

interface Source {
  document_id: string;
  filename?: string | null;
  doc_type?: string | null;
  chunk_index: number;
  score: number;
  text_preview: string;
}

interface Message {
  role: "user" | "assistant";
  text: string;
  sources?: Source[];
  streaming?: boolean;
}

export default function ChatPage() {
  const router = useRouter();
  const supabase = createClient();
  const [token, setToken] = useState("");
  const [messages, setMessages] = useState<Message[]>([
    { role: "assistant", text: "Hi! Ask me anything about your uploaded client documents." },
  ]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [docFilter, setDocFilter] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    supabase.auth.getSession().then(({ data: { session } }) => {
      if (!session) { router.push("/auth/login"); return; }
      setToken(session.access_token);
    });
  }, [router, supabase.auth]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function sendMessage() {
    if (!input.trim() || loading) return;
    if (!token) {
      setMessages(prev => [...prev, { role: "assistant", text: "Please log in again." }]);
      router.push("/auth/login");
      return;
    }

    const question = input.trim();
    setInput("");
    setMessages(prev => [...prev, { role: "user", text: question }, { role: "assistant", text: "", streaming: true }]);
    setLoading(true);

    try {
      const data = await apiRequest<{ answer: string; sources: Source[] }>("/chat/", {
        method: "POST",
        token,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question, doc_type: docFilter || null }),
      });
      setMessages(prev => replaceLastAssistant(prev, { text: data.answer, sources: data.sources, streaming: false }));
    } catch (err: unknown) {
      setMessages(prev => replaceLastAssistant(prev, { text: getErrorMessage(err, "Ask failed."), streaming: false }));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div style={s.page}>
      <AppNav active="chat" />
      <div style={s.layout}>
        <aside style={s.sidebar}>
          <div style={s.sidebarTitle}>Filter by source</div>
          {["", "whatsapp_export", "pdf"].map((type) => (
            <button key={type} style={{ ...s.filterBtn, ...(docFilter === type ? s.filterActive : {}) }} onClick={() => setDocFilter(type)}>
              {type === "" ? "All documents" : type === "whatsapp_export" ? "WhatsApp" : "PDFs"}
            </button>
          ))}
          <div style={{ ...s.sidebarTitle, marginTop: 28 }}>Suggested</div>
          {["What projects are currently active?", "Which invoices are overdue?", "What did Rohan Mehta agree to?"].map((question) => (
            <button key={question} style={s.suggestedBtn} onClick={() => setInput(question)}>{question}</button>
          ))}
        </aside>

        <main style={s.chatArea}>
          <div style={s.messages}>
            {messages.map((message, index) => (
              <div key={index} style={{ ...s.messageRow, ...(message.role === "user" ? s.userRow : {}) }}>
                <div style={{ ...s.bubble, ...(message.role === "user" ? s.userBubble : s.assistantBubble) }}>
                  <span style={s.messageText}>{message.text || (message.streaming ? "Thinking..." : "")}</span>
                  {message.sources && message.sources.length > 0 && (
                    <div style={s.sources}>
                      {message.sources.slice(0, 5).map((source) => (
                        <div key={`${source.document_id}-${source.chunk_index}`} style={s.sourceCard}>
                          <div style={s.sourceLabel}>
                            {source.filename || source.doc_type?.replace("_", " ") || "Document"} · chunk {source.chunk_index} · {source.score.toFixed(2)}
                          </div>
                          <div style={s.sourcePreview}>{source.text_preview}</div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}
            <div ref={bottomRef} />
          </div>
          <div style={s.inputRow}>
            <input style={s.input} value={input} onChange={(event) => setInput(event.target.value)} onKeyDown={(event) => event.key === "Enter" && sendMessage()} placeholder="Ask about your uploaded documents..." disabled={loading} />
            <button style={{ ...s.sendButton, opacity: loading || !input.trim() ? 0.4 : 1 }} onClick={sendMessage} disabled={loading || !input.trim()}>Ask</button>
          </div>
        </main>
      </div>
    </div>
  );
}

function replaceLastAssistant(messages: Message[], update: Partial<Message>): Message[] {
  const next = [...messages];
  const last = next[next.length - 1];
  next[next.length - 1] = { ...last, ...update };
  return next;
}

const s: Record<string, React.CSSProperties> = {
  page: { minHeight: "100vh", background: "#0d0d0d", fontFamily: "'DM Sans', system-ui, sans-serif", display: "flex", flexDirection: "column" },
  layout: { display: "flex", flex: 1, height: "calc(100vh - 56px)" },
  sidebar: { width: 220, borderRight: "1px solid #2a2a2a", background: "#141414", padding: "24px 16px", flexShrink: 0 },
  sidebarTitle: { fontSize: 10, fontFamily: "monospace", letterSpacing: "1.5px", textTransform: "uppercase", color: "#6b6659", marginBottom: 10 },
  filterBtn: { display: "block", width: "100%", textAlign: "left", background: "none", border: "none", color: "#9e9688", fontSize: 13, padding: "7px 10px", borderRadius: 6, cursor: "pointer", marginBottom: 2 },
  filterActive: { background: "#1c1c1c", color: "#e8d5b0", border: "1px solid #3a3a3a" },
  suggestedBtn: { display: "block", width: "100%", textAlign: "left", background: "none", border: "none", color: "#6b6659", fontSize: 12, padding: "6px 10px", borderRadius: 6, cursor: "pointer", lineHeight: 1.4 },
  chatArea: { flex: 1, display: "flex", flexDirection: "column", minWidth: 0 },
  messages: { flex: 1, overflowY: "auto", padding: "24px 32px", display: "flex", flexDirection: "column", gap: 16 },
  messageRow: { display: "flex", justifyContent: "flex-start" },
  userRow: { justifyContent: "flex-end" },
  bubble: { maxWidth: "72%", borderRadius: 12, padding: "12px 16px" },
  assistantBubble: { background: "#141414", border: "1px solid #2a2a2a" },
  userBubble: { background: "#e8d5b020", border: "1px solid #e8d5b033" },
  messageText: { fontSize: 14, color: "#e8e3da", lineHeight: 1.65, whiteSpace: "pre-wrap" },
  sources: { display: "flex", flexDirection: "column", gap: 7, marginTop: 12 },
  sourceCard: { background: "#1c1c1c", border: "1px solid #2a2a2a", padding: "7px 9px", borderRadius: 6 },
  sourceLabel: { fontSize: 10, fontFamily: "monospace", color: "#b5afa5", marginBottom: 4 },
  sourcePreview: { fontSize: 11, color: "#817b72", lineHeight: 1.45 },
  inputRow: { padding: "16px 24px", borderTop: "1px solid #2a2a2a", display: "flex", gap: 10 },
  input: { flex: 1, background: "#141414", border: "1px solid #2a2a2a", borderRadius: 10, padding: "12px 16px", color: "#e8e3da", fontSize: 14, outline: "none" },
  sendButton: { background: "#e8d5b0", color: "#0d0d0d", border: "none", borderRadius: 10, padding: "0 18px", fontSize: 13, fontWeight: 700, cursor: "pointer" },
};
