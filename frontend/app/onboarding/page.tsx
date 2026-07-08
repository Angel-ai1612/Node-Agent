"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { createClient } from "@/lib/supabase";
import { apiRequest, getErrorMessage } from "@/lib/api";

type Step = "profile" | "upload" | "connect";

interface BusinessProfile {
  business_name: string;
  gstin: string;
  phone: string;
  city: string;
  state: string;
}

export default function OnboardingPage() {
  const router = useRouter();
  const supabase = createClient();
  const [step, setStep] = useState<Step>("profile");
  const [profile, setProfile] = useState<BusinessProfile>({
    business_name: "", gstin: "", phone: "", city: "", state: "",
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [googleConnected, setGoogleConnected] = useState(false);

  async function saveProfile() {
    setSaving(true);
    setError("");
    const { data: { session } } = await supabase.auth.getSession();
    if (!session) {
      setSaving(false);
      router.push("/auth/login");
      return;
    }
    try {
      await apiRequest("/auth/profile", {
        method: "PUT",
        token: session.access_token,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(profile),
      });
      setStep("upload");
    } catch (e: unknown) {
      setError(getErrorMessage(e, "Could not save your profile."));
    } finally {
      setSaving(false);
    }
  }

  async function connectGoogle() {
    const { data: { session } } = await supabase.auth.getSession();
    if (!session) return;
    const res = await apiRequest<{ auth_url: string }>("/auth/google/connect", { token: session.access_token });
    window.location.href = res.auth_url;
  }

  const steps: { key: Step; label: string }[] = [
    { key: "profile", label: "Business profile" },
    { key: "upload",  label: "First document" },
    { key: "connect", label: "Connect tools" },
  ];

  const currentIdx = steps.findIndex(s => s.key === step);

  return (
    <div style={s.page}>
      <div style={s.card}>
        {/* Header */}
        <div style={s.logo}>Node-Agent</div>
        <p style={s.subtitle}>Let&apos;s set up your workspace in 3 steps</p>

        {/* Step indicators */}
        <div style={s.steps}>
          {steps.map((st, i) => (
            <div key={st.key} style={s.stepItem}>
              <div style={{ ...s.stepDot, ...(i <= currentIdx ? s.stepDotActive : {}) }}>
                {i < currentIdx ? "✓" : i + 1}
              </div>
              <span style={{ ...s.stepLabel, ...(i === currentIdx ? s.stepLabelActive : {}) }}>
                {st.label}
              </span>
              {i < steps.length - 1 && <div style={{ ...s.stepLine, ...(i < currentIdx ? s.stepLineActive : {}) }} />}
            </div>
          ))}
        </div>

        <hr style={s.hr} />

        {/* Step 1 — Business Profile */}
        {step === "profile" && (
          <div style={s.stepContent}>
            <h2 style={s.h2}>Your business details</h2>
            <p style={s.desc}>These appear on your invoices. You can change them later in Settings.</p>
            {error && <div style={s.errorBox}>{error}</div>}

            {(["business_name", "phone", "city", "state", "gstin"] as const).map((field) => (
              <div key={field} style={s.field}>
                <label style={s.label}>
                  {field === "business_name" ? "Business / Studio name" :
                   field === "gstin" ? "GSTIN (optional)" :
                   field.charAt(0).toUpperCase() + field.slice(1)}
                </label>
                <input
                  style={s.input}
                  value={profile[field]}
                  onChange={e => setProfile(p => ({ ...p, [field]: e.target.value }))}
                  placeholder={
                    field === "business_name" ? "Pixel Studio" :
                    field === "gstin" ? "29ABCDE1234F1Z5" :
                    field === "phone" ? "+91 98765 43210" :
                    field === "city" ? "Bengaluru" : "Karnataka"
                  }
                />
              </div>
            ))}

            <button
              style={{ ...s.btn, opacity: saving || !profile.business_name ? 0.5 : 1 }}
              onClick={saveProfile}
              disabled={saving || !profile.business_name}
            >
              {saving ? "Saving…" : "Continue →"}
            </button>
          </div>
        )}

        {/* Step 2 — Upload first document */}
        {step === "upload" && (
          <div style={s.stepContent}>
            <h2 style={s.h2}>Upload your first document</h2>
            <p style={s.desc}>
              Export a WhatsApp chat with a client as <strong>.txt</strong>, or upload a project brief PDF.
              The agent will read it and create your first client and project automatically.
            </p>

            <div style={s.uploadHint}>
              <div style={s.uploadHintTitle}>How to export a WhatsApp chat</div>
              <ol style={s.ol}>
                <li>Open the chat in WhatsApp</li>
                <li>Tap ⋮ (menu) → More → Export chat</li>
                <li>Choose &quot;Without media&quot;</li>
                <li>Save the .txt file and upload it here</li>
              </ol>
            </div>

            <div style={s.btnRow}>
              <button style={s.btnSecondary} onClick={() => setStep("connect")}>
                Skip for now
              </button>
              <button style={s.btn} onClick={() => { router.push("/dashboard?onboarding=1"); }}>
                Go to upload →
              </button>
            </div>
          </div>
        )}

        {/* Step 3 — Connect Google */}
        {step === "connect" && (
          <div style={s.stepContent}>
            <h2 style={s.h2}>Connect your tools</h2>
            <p style={s.desc}>
              Optional but powerful. Google Calendar syncs project deadlines.
              Gmail lets the agent read and index your client emails automatically.
            </p>

            <div style={s.connectCard}>
              <div style={s.connectLeft}>
                <div style={s.connectIcon}>📅</div>
                <div>
                  <div style={s.connectName}>Google Calendar + Gmail</div>
                  <div style={s.connectDesc}>Auto-create deadline events · Index client emails</div>
                </div>
              </div>
              {googleConnected ? (
                <span style={s.connectedBadge}>✓ Connected</span>
              ) : (
                <button style={s.connectBtn} onClick={connectGoogle}>Connect</button>
              )}
            </div>

            <div style={s.btnRow}>
              <button style={s.btnSecondary} onClick={() => router.push("/dashboard")}>
                Skip
              </button>
              <button style={s.btn} onClick={() => router.push("/dashboard")}>
                Go to dashboard →
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

const s: Record<string, React.CSSProperties> = {
  page:            { minHeight: "100vh", background: "#0d0d0d", display: "flex", alignItems: "center", justifyContent: "center", fontFamily: "'DM Sans', system-ui, sans-serif", padding: "24px" },
  card:            { background: "#141414", border: "1px solid #2a2a2a", borderRadius: 14, padding: "40px", width: "100%", maxWidth: 520 },
  logo:            { fontFamily: "Georgia, serif", fontSize: 20, color: "#e8d5b0", marginBottom: 6 },
  subtitle:        { fontSize: 13, color: "#6b6659", marginBottom: 28 },
  steps:           { display: "flex", alignItems: "center", gap: 0, marginBottom: 24 },
  stepItem:        { display: "flex", alignItems: "center", gap: 8, flex: 1 },
  stepDot:         { width: 26, height: 26, borderRadius: "50%", background: "#1c1c1c", border: "1px solid #2a2a2a", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 11, fontFamily: "monospace", color: "#6b6659", flexShrink: 0 },
  stepDotActive:   { background: "#e8d5b020", border: "1px solid #e8d5b0", color: "#e8d5b0" },
  stepLabel:       { fontSize: 12, color: "#6b6659", whiteSpace: "nowrap" as any },
  stepLabelActive: { color: "#e8e3da" },
  stepLine:        { flex: 1, height: 1, background: "#2a2a2a", margin: "0 8px" },
  stepLineActive:  { background: "#e8d5b044" },
  hr:              { border: "none", borderTop: "1px solid #2a2a2a", margin: "0 0 24px" },
  stepContent:     { display: "flex", flexDirection: "column", gap: 16 },
  h2:              { fontSize: 18, fontWeight: 600, color: "#e8e3da", marginBottom: 0 },
  desc:            { fontSize: 13, color: "#6b6659", lineHeight: 1.6, margin: 0 },
  errorBox:        { border: "1px solid #f8717133", background: "#f8717114", color: "#fca5a5", borderRadius: 8, padding: "10px 12px", fontSize: 13, lineHeight: 1.5 },
  field:           { display: "flex", flexDirection: "column", gap: 6 },
  label:           { fontSize: 12, color: "#9e9688", fontWeight: 500 },
  input:           { background: "#1c1c1c", border: "1px solid #2a2a2a", borderRadius: 7, padding: "10px 12px", color: "#e8e3da", fontSize: 14, outline: "none" },
  btn:             { background: "#e8d5b0", color: "#0d0d0d", border: "none", borderRadius: 7, padding: "11px 20px", fontSize: 14, fontWeight: 600, cursor: "pointer", alignSelf: "flex-end" as any },
  btnSecondary:    { background: "none", border: "1px solid #2a2a2a", borderRadius: 7, padding: "10px 20px", fontSize: 14, color: "#6b6659", cursor: "pointer" },
  btnRow:          { display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 8 },
  uploadHint:      { background: "#1c1c1c", border: "1px solid #2a2a2a", borderRadius: 8, padding: "16px 20px" },
  uploadHintTitle: { fontSize: 13, fontWeight: 600, color: "#9e9688", marginBottom: 10 },
  ol:              { paddingLeft: 20, margin: 0, color: "#6b6659", fontSize: 13, lineHeight: 1.8 },
  connectCard:     { background: "#1c1c1c", border: "1px solid #2a2a2a", borderRadius: 10, padding: "16px 20px", display: "flex", justifyContent: "space-between", alignItems: "center" },
  connectLeft:     { display: "flex", alignItems: "center", gap: 14 },
  connectIcon:     { fontSize: 24 },
  connectName:     { fontSize: 14, fontWeight: 600, color: "#e8e3da", marginBottom: 3 },
  connectDesc:     { fontSize: 12, color: "#6b6659" },
  connectBtn:      { background: "#e8d5b010", border: "1px solid #e8d5b033", borderRadius: 6, padding: "6px 14px", fontSize: 13, color: "#e8d5b0", cursor: "pointer" },
  connectedBadge:  { fontSize: 12, color: "#4ade80", fontFamily: "monospace" },
};
