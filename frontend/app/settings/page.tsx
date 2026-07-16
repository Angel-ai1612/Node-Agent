"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { AppNav } from "@/components/AppNav";
import { createClient } from "@/lib/supabase";
import { apiRequest, getErrorMessage } from "@/lib/api";

interface BillingStatus {
  plan: string;
  plan_name: string;
  price_inr: number;
  subscription_status: string;
  limits: Record<string, number | boolean>;
  usage_today: Record<string, number>;
}

interface Plan {
  name: string;
  price_inr: number;
  features: string[];
}

interface UsagePeriod {
  uploads: number;
  asks: number;
  analyzes: number;
  agent_runs: number;
  indexed_documents: number;
  failed_documents: number;
  review_approvals: number;
  invoice_drafts: number;
  invoice_pdfs: number;
  whatsapp_links: number;
}

interface UsageSummary {
  today: UsagePeriod;
  month: UsagePeriod;
  last_activity: {
    event_type: string;
    created_at: string;
    metadata: Record<string, unknown>;
  } | null;
}

function SettingsPageInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const supabase = createClient();

  const [token, setToken] = useState("");
  const [billing, setBilling] = useState<BillingStatus | null>(null);
  const [plans, setPlans] = useState<Record<string, Plan>>({});
  const [usage, setUsage] = useState<UsageSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [usageRefreshing, setUsageRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [activeTab, setActiveTab] = useState<"billing" | "profile" | "integrations">("billing");
  const [googleConnected, setGoogleConnected] = useState(searchParams.get("google") === "connected");
  const [subscribing, setSubscribing] = useState<string | null>(null);

  useEffect(() => {
    supabase.auth.getSession().then(async ({ data: { session } }) => {
      if (!session) { router.push("/auth/login"); return; }
      const tok = session.access_token;
      setToken(tok);
      try {
        const [b, p, u] = await Promise.all([
          apiRequest<BillingStatus>("/billing/status", { token: tok }),
          apiRequest<Record<string, Plan>>("/billing/plans"),
          apiRequest<UsageSummary>("/usage/summary", { token: tok }),
        ]);
        setBilling(b);
        setPlans(p);
        setUsage(u);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not load settings.");
      } finally {
        setLoading(false);
      }
    });
  }, []);

  async function refreshUsage() {
    if (!token) return;
    setUsageRefreshing(true);
    setError("");
    try {
      setUsage(await apiRequest<UsageSummary>("/usage/summary", { token }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not refresh usage.");
    } finally {
      setUsageRefreshing(false);
    }
  }

  async function subscribe(planKey: string) {
    setSubscribing(planKey);
    try {
      const res = await apiRequest<{ subscription_id: string; razorpay_key: string; amount: number }>("/billing/subscribe", {
        method: "POST",
        token,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ plan: planKey }),
      });
      // In production: open Razorpay checkout JS here
      // For now: show subscription ID to confirm flow works
      alert(`Subscription created: ${res.subscription_id}\n\nIn production, Razorpay checkout opens here.`);
    } catch (e: unknown) {
      alert(`Error: ${getErrorMessage(e)}`);
    }
    setSubscribing(null);
  }

  async function connectGoogle() {
    try {
      const res = await apiRequest<{ auth_url: string }>("/auth/google/connect", { token });
      window.location.href = res.auth_url;
    } catch (e: unknown) {
      alert(`Error: ${getErrorMessage(e)}`);
    }
  }

  return (
    <div style={s.page}>
      <AppNav active="settings" />

      <main style={s.main}>
        <h1 style={s.h1}>Settings</h1>

        {/* Tabs */}
        <div style={s.tabs}>
          {(["billing", "profile", "integrations"] as const).map(tab => (
            <button key={tab} style={{ ...s.tab, ...(activeTab === tab ? s.tabActive : {}) }} onClick={() => setActiveTab(tab)}>
              {tab.charAt(0).toUpperCase() + tab.slice(1)}
            </button>
          ))}
        </div>

        {error ? <div style={s.errorBox}>{error}</div> : loading ? <p style={s.muted}>Loading…</p> : (
          <>
            {/* ── Billing tab ── */}
            {activeTab === "billing" && billing && (
              <div style={s.tabContent}>
                {/* Current plan */}
                <div style={s.currentPlan}>
                  <div>
                    <div style={s.currentPlanName}>{billing.plan_name} plan</div>
                    <div style={s.currentPlanSub}>
                      {billing.subscription_status === "active"
                        ? `₹${billing.price_inr}/month · Active`
                        : billing.subscription_status === "inactive" && billing.plan === "starter"
                        ? "Free tier"
                        : billing.subscription_status}
                    </div>
                  </div>
                  {billing.subscription_status === "active" && (
                    <button style={s.cancelBtn} onClick={async () => {
                      try {
                        await apiRequest("/billing/cancel", { method: "POST", token });
                        alert("Subscription will cancel at end of billing cycle.");
                      } catch (e: unknown) {
                        alert(`Error: ${getErrorMessage(e)}`);
                      }
                    }}>Cancel</button>
                  )}
                </div>

                {/* Usage today */}
                <div style={s.usageSection}>
                  <div style={s.usageHeader}>
                    <div style={s.usageTitle}>Usage today</div>
                    <button
                      type="button"
                      style={{ ...s.usageRefresh, opacity: usageRefreshing ? 0.6 : 1 }}
                      onClick={refreshUsage}
                      disabled={usageRefreshing}
                    >
                      {usageRefreshing ? "Refreshing…" : "Refresh usage"}
                    </button>
                  </div>
                  <div style={s.usageGrid}>
                    {[
                      { key: "uploads", label: "Uploads", limit: billing.limits.uploads_per_day as number },
                      { key: "agent_runs", label: "Agent runs", limit: billing.limits.agent_runs_per_day as number },
                      { key: "asks", label: "Ask queries", limit: billing.limits.chat_per_day as number },
                    ].map(({ key, label, limit }) => {
                      const used = usage?.today[key as keyof UsagePeriod] || 0;
                      const pct = limit > 0 ? Math.min((used / limit) * 100, 100) : 0;
                      return (
                        <div key={key} style={s.usageItem}>
                          <div style={s.usageLabel}>{label}</div>
                          <div style={s.usageBar}>
                            <div style={{ ...s.usageFill, width: `${pct}%`, background: pct > 80 ? "#f87171" : "#e8d5b0" }} />
                          </div>
                          <div style={s.usageCount}>{used} / {limit}</div>
                        </div>
                      );
                    })}
                  </div>
                  {usage && (
                    <div style={s.usageDetail}>
                      Today: {usage.today.analyzes} analyzes · {usage.today.indexed_documents} indexed · {usage.today.failed_documents} failed
                      <br />
                      Today workflow: {usage.today.review_approvals} approvals · {usage.today.invoice_drafts} invoice drafts · {usage.today.invoice_pdfs} PDFs · {usage.today.whatsapp_links} WhatsApp links
                      <br />
                      This month: {usage.month.uploads} uploads · {usage.month.asks} asks · {usage.month.agent_runs} agent runs · {usage.month.invoice_drafts} invoice drafts
                      <br />
                      Last activity: {usage.last_activity
                        ? `${usage.last_activity.event_type.replace(/_/g, " ")} · ${new Date(usage.last_activity.created_at).toLocaleString()}`
                        : "No activity recorded yet"}
                    </div>
                  )}
                </div>

                {/* Plan cards */}
                <div style={s.planGrid}>
                  {Object.entries(plans).map(([key, plan]) => {
                    const isCurrent = billing.plan === key;
                    return (
                      <div key={key} style={{ ...s.planCard, ...(isCurrent ? s.planCardCurrent : {}) }}>
                        {isCurrent && <div style={s.currentBadge}>Current plan</div>}
                        <div style={s.planName}>{plan.name}</div>
                        <div style={s.planPrice}>₹{plan.price_inr}<span style={s.planPer}>/mo</span></div>
                        <ul style={s.featureList}>
                          {plan.features.map((f, i) => (
                            <li key={i} style={s.featureItem}>✓ {f}</li>
                          ))}
                        </ul>
                        {!isCurrent && (
                          <button
                            style={{ ...s.upgradeBtn, opacity: subscribing === key ? 0.6 : 1 }}
                            onClick={() => subscribe(key)}
                            disabled={subscribing === key}
                          >
                            {subscribing === key ? "Processing…" : `Switch to ${plan.name}`}
                          </button>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {/* ── Integrations tab ── */}
            {activeTab === "integrations" && (
              <div style={s.tabContent}>
                <div style={s.intCard}>
                  <div style={s.intLeft}>
                    <span style={{ fontSize: 28 }}>📅</span>
                    <div>
                      <div style={s.intName}>Google Calendar + Gmail</div>
                      <div style={s.intDesc}>Auto-create deadline events · Index client emails every 15 minutes</div>
                    </div>
                  </div>
                  {googleConnected ? (
                    <span style={s.connectedBadge}>✓ Connected</span>
                  ) : (
                    <button style={s.connectBtn} onClick={connectGoogle}>Connect</button>
                  )}
                </div>

                <div style={{ ...s.intCard, opacity: 0.5 }}>
                  <div style={s.intLeft}>
                    <span style={{ fontSize: 28 }}>💬</span>
                    <div>
                      <div style={s.intName}>WhatsApp Business API</div>
                      <div style={s.intDesc}>Receive WhatsApp messages directly (coming soon)</div>
                    </div>
                  </div>
                  <span style={s.soonBadge}>Coming soon</span>
                </div>
              </div>
            )}

            {/* ── Profile tab ── */}
            {activeTab === "profile" && (
              <div style={s.tabContent}>
                <p style={s.muted}>Profile editing available in dashboard → onboarding. Full profile editor coming in v0.2.</p>
              </div>
            )}
          </>
        )}
      </main>
    </div>
  );
}

const s: Record<string, React.CSSProperties> = {
  page:           { minHeight: "100vh", background: "#0d0d0d", fontFamily: "'DM Sans', system-ui, sans-serif" },
  nav:            { borderBottom: "1px solid #2a2a2a", background: "#141414", padding: "0 32px", height: 56, display: "flex", alignItems: "center", justifyContent: "space-between" },
  wordmark:       { fontFamily: "Georgia, serif", fontSize: 18, color: "#e8d5b0" },
  navLinks:       { display: "flex", gap: 24 },
  navLink:        { fontSize: 13, color: "#6b6659", textDecoration: "none" },
  navLinkActive:  { color: "#e8d5b0" },
  main:           { maxWidth: 860, margin: "0 auto", padding: "48px 24px" },
  h1:             { fontSize: 24, fontWeight: 600, color: "#e8e3da", marginBottom: 24 },
  muted:          { fontSize: 14, color: "#6b6659" },
  errorBox:       { border: "1px solid #f8717133", background: "#f8717114", color: "#fca5a5", borderRadius: 8, padding: "12px 14px", fontSize: 13, lineHeight: 1.5 },
  tabs:           { display: "flex", gap: 2, marginBottom: 32, background: "#141414", border: "1px solid #2a2a2a", borderRadius: 8, padding: 4, width: "fit-content" },
  tab:            { background: "none", border: "none", color: "#6b6659", padding: "8px 18px", borderRadius: 6, fontSize: 13, cursor: "pointer" },
  tabActive:      { background: "#1c1c1c", color: "#e8e3da" },
  tabContent:     { display: "flex", flexDirection: "column", gap: 20 },
  currentPlan:    { background: "#141414", border: "1px solid #e8d5b033", borderRadius: 10, padding: "18px 22px", display: "flex", justifyContent: "space-between", alignItems: "center" },
  currentPlanName:{ fontSize: 16, fontWeight: 600, color: "#e8d5b0", marginBottom: 4 },
  currentPlanSub: { fontSize: 13, color: "#6b6659" },
  cancelBtn:      { background: "none", border: "1px solid #f8717144", color: "#f87171", borderRadius: 6, padding: "6px 14px", fontSize: 12, cursor: "pointer" },
  usageSection:   { background: "#141414", border: "1px solid #2a2a2a", borderRadius: 10, padding: "18px 22px" },
  usageHeader:    { display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, marginBottom: 14 },
  usageTitle:     { fontSize: 12, fontFamily: "monospace", letterSpacing: "1px", textTransform: "uppercase" as any, color: "#6b6659" },
  usageRefresh:   { background: "none", border: "1px solid #e8d5b033", borderRadius: 6, padding: "6px 10px", color: "#e8d5b0", fontSize: 11, cursor: "pointer" },
  usageGrid:      { display: "flex", flexDirection: "column", gap: 12 },
  usageItem:      { display: "grid", gridTemplateColumns: "120px 1fr 80px", alignItems: "center", gap: 12 },
  usageLabel:     { fontSize: 13, color: "#9e9688" },
  usageBar:       { height: 6, background: "#2a2a2a", borderRadius: 3, overflow: "hidden" },
  usageFill:      { height: "100%", borderRadius: 3, transition: "width 0.3s" },
  usageCount:     { fontSize: 12, fontFamily: "monospace", color: "#6b6659", textAlign: "right" as any },
  usageDetail:    { marginTop: 14, paddingTop: 12, borderTop: "1px solid #2a2a2a", fontSize: 11, lineHeight: 1.7, color: "#817b72", fontFamily: "monospace" },
  planGrid:       { display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 12 },
  planCard:       { background: "#141414", border: "1px solid #2a2a2a", borderRadius: 10, padding: "20px", display: "flex", flexDirection: "column", gap: 10, position: "relative" as any },
  planCardCurrent:{ border: "1px solid #e8d5b044" },
  currentBadge:   { position: "absolute" as any, top: -10, left: 16, background: "#e8d5b0", color: "#0d0d0d", fontSize: 10, fontWeight: 700, padding: "2px 8px", borderRadius: 4 },
  planName:       { fontSize: 15, fontWeight: 600, color: "#e8e3da" },
  planPrice:      { fontSize: 26, fontWeight: 700, fontFamily: "monospace", color: "#e8d5b0" },
  planPer:        { fontSize: 13, fontWeight: 400, color: "#6b6659" },
  featureList:    { listStyle: "none", padding: 0, margin: 0, display: "flex", flexDirection: "column", gap: 6, flex: 1 },
  featureItem:    { fontSize: 12, color: "#9e9688" },
  upgradeBtn:     { background: "#e8d5b0", color: "#0d0d0d", border: "none", borderRadius: 6, padding: "10px", fontSize: 13, fontWeight: 600, cursor: "pointer", marginTop: "auto" },
  intCard:        { background: "#141414", border: "1px solid #2a2a2a", borderRadius: 10, padding: "18px 22px", display: "flex", justifyContent: "space-between", alignItems: "center" },
  intLeft:        { display: "flex", alignItems: "center", gap: 16 },
  intName:        { fontSize: 14, fontWeight: 600, color: "#e8e3da", marginBottom: 4 },
  intDesc:        { fontSize: 12, color: "#6b6659" },
  connectBtn:     { background: "#e8d5b010", border: "1px solid #e8d5b033", borderRadius: 6, padding: "7px 16px", fontSize: 13, color: "#e8d5b0", cursor: "pointer" },
  connectedBadge: { fontSize: 12, color: "#4ade80", fontFamily: "monospace" },
  soonBadge:      { fontSize: 11, color: "#6b6659", fontFamily: "monospace", border: "1px solid #2a2a2a", padding: "3px 8px", borderRadius: 4 },
};

export default function SettingsPage() {
  return (
    <Suspense fallback={null}>
      <SettingsPageInner />
    </Suspense>
  );
}
