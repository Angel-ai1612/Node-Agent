"use client";

export default function ErrorBoundary({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <main style={styles.page}>
      <section style={styles.panel}>
        <h1 style={styles.title}>Something went wrong</h1>
        <p style={styles.message}>{error.message || "The app hit an unexpected render error."}</p>
        <button style={styles.button} onClick={reset}>Try again</button>
      </section>
    </main>
  );
}

const styles: Record<string, React.CSSProperties> = {
  page: {
    minHeight: "100vh",
    background: "#0d0d0d",
    color: "#e8e3da",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    fontFamily: "'DM Sans', system-ui, sans-serif",
    padding: 24,
  },
  panel: {
    width: "100%",
    maxWidth: 420,
    background: "#141414",
    border: "1px solid #2a2a2a",
    borderRadius: 10,
    padding: 24,
  },
  title: { fontSize: 20, margin: "0 0 10px", fontWeight: 700 },
  message: { fontSize: 14, color: "#9e9688", lineHeight: 1.5, margin: "0 0 18px" },
  button: {
    background: "#e8d5b0",
    color: "#0d0d0d",
    border: "none",
    borderRadius: 7,
    padding: "10px 16px",
    fontSize: 13,
    fontWeight: 700,
    cursor: "pointer",
  },
};
