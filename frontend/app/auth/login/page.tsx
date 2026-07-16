"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { createClient } from "@/lib/supabase";

export default function LoginPage() {
  const router = useRouter();
  const supabase = createClient();

  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [signupDone, setSignupDone] = useState(false);

  async function handleSubmit() {
    if (loading) return;
    setLoading(true);
    setError("");

    try {
      if (mode === "signin") {
        const { error } = await supabase.auth.signInWithPassword({ email, password });
        if (error) {
          setError(error.message);
        } else {
          router.push("/dashboard");
          router.refresh();
        }
      } else {
        const { error } = await supabase.auth.signUp({ email, password });
        if (error) {
          setError(error.message);
        } else {
          setSignupDone(true);
        }
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Authentication request failed. Check your connection and try again.");
    } finally {
      setLoading(false);
    }
  }

  if (signupDone) {
    return (
      <div style={styles.container}>
        <div style={styles.card}>
          <div style={styles.checkmark}>✓</div>
          <h2 style={styles.title}>Check your email</h2>
          <p style={styles.sub}>
            We sent a confirmation link to <strong>{email}</strong>.
            Click it to activate your account, then sign in.
          </p>
          <button style={styles.linkBtn} onClick={() => { setSignupDone(false); setMode("signin"); }}>
            Back to sign in
          </button>
        </div>
      </div>
    );
  }

  return (
    <div style={styles.container}>
      <div style={styles.card}>
        {/* Logo */}
        <div style={styles.logo}>Node-Agent</div>
        <p style={styles.sub}>
          {mode === "signin" ? "Sign in to your account" : "Create your account"}
        </p>

        {/* Fields */}
        <div style={styles.field}>
          <label style={styles.label}>Email</label>
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@agency.com"
            style={styles.input}
            onKeyDown={(e) => e.key === "Enter" && handleSubmit()}
            autoFocus
          />
        </div>

        <div style={styles.field}>
          <label style={styles.label}>Password</label>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="••••••••"
            style={styles.input}
            onKeyDown={(e) => e.key === "Enter" && handleSubmit()}
          />
        </div>

        {error && <div style={styles.error}>{error}</div>}

        <button
          style={{ ...styles.btn, opacity: loading ? 0.6 : 1 }}
          onClick={handleSubmit}
          disabled={loading}
        >
          {loading ? "Please wait…" : mode === "signin" ? "Sign in" : "Create account"}
        </button>

        <div style={styles.toggle}>
          {mode === "signin" ? (
            <>Don&apos;t have an account?{" "}
              <button style={styles.linkBtn} onClick={() => { setMode("signup"); setError(""); }}>
                Sign up
              </button>
            </>
          ) : (
            <>Already have an account?{" "}
              <button style={styles.linkBtn} onClick={() => { setMode("signin"); setError(""); }}>
                Sign in
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  container: {
    minHeight: "100vh",
    background: "#0d0d0d",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    fontFamily: "'DM Sans', system-ui, sans-serif",
  },
  card: {
    background: "#141414",
    border: "1px solid #2a2a2a",
    borderRadius: 12,
    padding: "40px 36px",
    width: "100%",
    maxWidth: 380,
  },
  logo: {
    fontFamily: "Georgia, serif",
    fontSize: 22,
    color: "#e8d5b0",
    marginBottom: 6,
    letterSpacing: "-0.5px",
  },
  sub: {
    fontSize: 13,
    color: "#6b6659",
    marginBottom: 28,
  },
  field: {
    marginBottom: 16,
  },
  label: {
    display: "block",
    fontSize: 12,
    color: "#9e9688",
    marginBottom: 6,
    fontWeight: 500,
  },
  input: {
    width: "100%",
    background: "#1c1c1c",
    border: "1px solid #2a2a2a",
    borderRadius: 7,
    padding: "10px 12px",
    color: "#e8e3da",
    fontSize: 14,
    outline: "none",
    boxSizing: "border-box",
  },
  error: {
    background: "#f871711a",
    border: "1px solid #f8717133",
    borderRadius: 6,
    padding: "8px 12px",
    color: "#f87171",
    fontSize: 13,
    marginBottom: 14,
  },
  btn: {
    width: "100%",
    background: "#e8d5b0",
    color: "#0d0d0d",
    border: "none",
    borderRadius: 7,
    padding: "11px",
    fontSize: 14,
    fontWeight: 600,
    cursor: "pointer",
    marginTop: 4,
    marginBottom: 18,
  },
  toggle: {
    textAlign: "center",
    fontSize: 13,
    color: "#6b6659",
  },
  linkBtn: {
    background: "none",
    border: "none",
    color: "#e8d5b0",
    cursor: "pointer",
    fontSize: 13,
    padding: 0,
    textDecoration: "underline",
  },
  checkmark: {
    fontSize: 32,
    color: "#4ade80",
    marginBottom: 12,
  },
  title: {
    fontSize: 18,
    color: "#e8e3da",
    fontWeight: 600,
    marginBottom: 8,
  },
};
