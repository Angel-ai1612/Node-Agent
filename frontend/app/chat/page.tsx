"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { createClient } from "@/lib/supabase";

interface Message {
  role: "user" | "assistant";
  text: string;
  sources?: { doc_id: string; doc_type: string; score: number }[];
  streaming?: boolean;
}

const WS_URL = process.env.NEXT_PUBLIC_WS_URL ?? "ws://localhost:8000";

export default function ChatPage() {
  const router = useRouter();
  const supabase = createClient();
  const [token, setToken] = useState("");
  const [messages, setMessages] = useState<Message[]>([
    {
      role: "assistant",
      text: "Hi! Ask me anything about your clients, projects, or documents. I'll search through everything you've uploaded.",
    },
  ]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [docFilter, setDocFilter] = useState<string>("");
  const wsRef = useRef<WebSocket | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    supabase.auth.getSession().then(({ data: { session } }) => {
      if (!session) { router.push("/auth/login"); return; }
      setToken(session.access_token);
    });
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  function sendMessage() {
    if (!input.trim() || loading || !token) return;

    const userMsg = input.trim();
    setInput("");
    setMessages(prev => [...prev, { role: "user", text: userMsg }]);
    setLoading(true);

    // Add empty assistant message to stream into
    setMessages(prev => [...prev, { role: "assistant", text: "", streaming: true }]);

    const ws = new WebSocket(`${WS_URL}/chat/stream`);
    wsRef.current = ws;

    ws.onopen = () => {
      ws.send(JSON.stringify({
        query: userMsg,
        token,
        doc_type: docFilter || null,
        top_k: 8,
      }));
    };

    ws.onmessage = (evt) => {
      const data = JSON.parse(evt.data);

      if (data.type === "token") {
        setMessages(prev => {
          const next = [...prev];
          const last = { ...next[next.length - 1] };
          last.text += data.text;
          next[next.length - 1] = last;
          return next;
        });
      }

      if (data.type === "done") {
        setMessages(prev => {
          const next = [...prev];
          const last = { ...next[next.length - 1], streaming: false, sources: data.sources };
          next[next.length - 1] = last;
          return next;
        });
        setLoading(false);
        ws.close();
      }

      if (data.type === "error") {
        setMessages(prev => {
          const next = [...prev];
          const last = { ...next[next.length - 1], text: `Error: ${data.text}`, streaming: false };
          next[next.length - 1] = last;
          return next;
        });
        setLoading(false);
        ws.close();
      }
    };

    ws.onerror = () => {
      setMessages(prev => {
        const next = [...prev];
        const last = { ...next[next.length - 1], text: "Connection error. Please try again.", streaming: false };
        next[next.length - 1] = last;
        return next;
      });
      setLoading(false);
    };
  }

  const suggestedQueries = [
    "What projects are currently active?",
    "Which invoices are overdue?",
    "What did Rohan Mehta agree to?",
    "What's the total revenue this month?",
    "Which clients haven't paid yet?",
  ];

  return (
    <div style={s.page}>
      {/* Nav */}
      <nav style={s.nav}>
        <span style={s.wordmark}>Node-Agent</span>
        <div style={s.navLinks}>
          <a href="/dashboard" style={s.navLink}>Dashboard</a>
          <a href="/clients" style={s.navLink}>Clients</a>
          <a href="/projects" style={s.navLink}>Projects</a>
          <a href="/invoices" style={s.navLink}>Invoices</a>
          <a href="/chat" style={{ ...s.navLink, color: "#e8d5b0" }}>Ask</a>
        </div>
      </nav>

      <div style={s.layout}>
        {/* Sidebar */}
        <aside style={s.sidebar}>
          <div style={s.sidebarTitle}>Filter by source</div>
          {["", "whatsapp_export", "pdf", "email"].map((type) => (
            <button
              key={type}
              style={{ ...s.filterBtn, ...(docFilter === type ? s.filterActive : {}) }}
              onClick={() => setDocFilter(type)}
            >
              {type === "" ? "All documents" : type === "whatsapp_export" ? "💬 WhatsApp" : type === "pdf" ? "📄 PDFs" : "✉️ Email"}
            </button>
          ))}

          <div style={{ ...s.sidebarTitle, marginTop: 28 }}>Suggested</div>
          {suggestedQueries.map((q) => (
            <button
              key={q}
              style={s.suggBtn}
              onClick={() => { setInput(q); }}
            >
              {q}
            </button>
          ))}
        </aside>

        {/* Chat area */}
        <div style={s.chatArea}>
          <div style={s.messages}>
            {messages.map((msg, i) => (
              <div key={i} style={{ ...s.msgRow, ...(msg.role === "user" ? s.msgRowUser : {}) }}>
                <div style={{ ...s.bubble, ...(msg.role === "user" ? s.bubbleUser : s.bubbleAssistant) }}>
                  <span style={s.msgText}>
                    {msg.text}
                    {msg.streaming && <span style={s.cursor}>▍</span>}
                  </span>
                  {msg.sources && msg.sources.length > 0 && (
                    <div style={s.sources}>
                      {msg.sources.slice(0, 3).map((src, j) => (
                        <span key={j} style={s.sourceChip}>
                          {src.doc_type.replace("_", " ")} · {src.score.toFixed(2)}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}
            <div ref={bottomRef} />
          </div>

          {/* Input */}
          <div style={s.inputRow}>
            <input
              style={s.input}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && !e.shiftKey && sendMessage()}
              placeholder="Ask anything about your clients, projects, or documents…"
              disabled={loading}
            />
            <button
              style={{ ...s.sendBtn, opacity: loading || !input.trim() ? 0.4 : 1 }}
              onClick={sendMessage}
              disabled={loading || !input.trim()}
            >
              {loading ? "…" : "↑"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

const s: Record<string, React.CSSProperties> = {
  page:            { minHeight: "100vh", background: "#0d0d0d", fontFamily: "'DM Sans', system-ui, sans-serif", display: "flex", flexDirection: "column" },
  nav:             { borderBottom: "1px solid #2a2a2a", background: "#141414", padding: "0 32px", height: 56, display: "flex", alignItems: "center", justifyContent: "space-between", flexShrink: 0 },
  wordmark:        { fontFamily: "Georgia, serif", fontSize: 18, color: "#e8d5b0" },
  navLinks:        { display: "flex", gap: 24 },
  navLink:         { fontSize: 13, color: "#6b6659", textDecoration: "none" },
  layout:          { display: "flex", flex: 1, overflow: "hidden", height: "calc(100vh - 56px)" },
  sidebar:         { width: 220, borderRight: "1px solid #2a2a2a", background: "#141414", padding: "24px 16px", flexShrink: 0, overflowY: "auto" as any },
  sidebarTitle:    { fontSize: 10, fontFamily: "monospace", letterSpacing: "1.5px", textTransform: "uppercase" as any, color: "#6b6659", marginBottom: 10 },
  filterBtn:       { display: "block", width: "100%", textAlign: "left" as any, background: "none", border: "none", color: "#9e9688", fontSize: 13, padding: "7px 10px", borderRadius: 6, cursor: "pointer", marginBottom: 2 },
  filterActive:    { background: "#1c1c1c", color: "#e8d5b0", border: "1px solid #3a3a3a" },
  suggBtn:         { display: "block", width: "100%", textAlign: "left" as any, background: "none", border: "none", color: "#6b6659", fontSize: 12, padding: "6px 10px", borderRadius: 6, cursor: "pointer", marginBottom: 2, lineHeight: 1.4 },
  chatArea:        { flex: 1, display: "flex", flexDirection: "column" as any, overflow: "hidden" },
  messages:        { flex: 1, overflowY: "auto" as any, padding: "24px 32px", display: "flex", flexDirection: "column" as any, gap: 16 },
  msgRow:          { display: "flex", justifyContent: "flex-start" },
  msgRowUser:      { justifyContent: "flex-end" },
  bubble:          { maxWidth: "72%", borderRadius: 12, padding: "12px 16px" },
  bubbleAssistant: { background: "#141414", border: "1px solid #2a2a2a" },
  bubbleUser:      { background: "#e8d5b020", border: "1px solid #e8d5b033" },
  msgText:         { fontSize: 14, color: "#e8e3da", lineHeight: 1.65, whiteSpace: "pre-wrap" as any },
  cursor:          { animation: "blink 1s step-end infinite", color: "#e8d5b0" },
  sources:         { display: "flex", gap: 6, flexWrap: "wrap" as any, marginTop: 10 },
  sourceChip:      { fontSize: 10, fontFamily: "monospace", background: "#1c1c1c", border: "1px solid #2a2a2a", color: "#6b6659", padding: "2px 7px", borderRadius: 4 },
  inputRow:        { padding: "16px 24px", borderTop: "1px solid #2a2a2a", display: "flex", gap: 10, background: "#0d0d0d" },
  input:           { flex: 1, background: "#141414", border: "1px solid #2a2a2a", borderRadius: 10, padding: "12px 16px", color: "#e8e3da", fontSize: 14, outline: "none" },
  sendBtn:         { background: "#e8d5b0", color: "#0d0d0d", border: "none", borderRadius: 10, width: 44, height: 44, fontSize: 18, fontWeight: 700, cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center" },
};
