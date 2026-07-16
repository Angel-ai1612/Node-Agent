const BACKEND_URL = process.env.NEXT_PUBLIC_BACKEND_URL ?? "http://localhost:8000";
export const WS_URL = process.env.NEXT_PUBLIC_WS_URL ?? "ws://localhost:8000";

export function getErrorMessage(err: unknown, fallback = "Unexpected error"): string {
  return err instanceof Error ? err.message : String(err || fallback);
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit & { token?: string } = {}
): Promise<T> {
  const { token, ...init } = options;
  const headers: Record<string, string> = {
    ...(init.headers as Record<string, string>),
  };
  if (token) headers["Authorization"] = `Bearer ${token}`;

  let res: Response;
  try {
    res = await fetch(`${BACKEND_URL}${path}`, { ...init, headers, cache: init.cache ?? "no-store" });
  } catch (err) {
    const message = err instanceof Error ? err.message : "Unknown network error";
    throw new Error(`Backend is unreachable at ${BACKEND_URL}: ${message}`);
  }

  if (!res.ok) {
    const body = await res.text();
    let detail = body;
    try {
      const parsed = JSON.parse(body);
      detail = parsed.detail ?? parsed.message ?? body;
    } catch (err) {
      console.warn("Could not parse API error response as JSON", err);
    }
    throw new Error(`API error ${res.status}: ${detail}`);
  }
  return res.json();
}

export async function uploadDocument(
  file: File,
  token: string
): Promise<{ doc_id: string; status: string; doc_type: string; text_length?: number }> {
  const form = new FormData();
  form.append("file", file);
  return apiRequest("/documents/upload", {
    method: "POST",
    body: form,
    token,
  });
}

export interface DocumentStatus {
  id: string;
  filename: string | null;
  doc_type: string;
  status: "pending" | "processing" | "indexed" | "failed";
}

export async function getDocumentStatus(docId: string, token: string): Promise<DocumentStatus> {
  return apiRequest<DocumentStatus>(`/documents/${docId}`, { token });
}

export function openIngestionStream(
  docId: string,
  token: string,
  onEvent: (event: { event: string; status?: string; message?: string }) => void
): WebSocket {
  const ws = new WebSocket(`${WS_URL}/documents/stream/${docId}?token=${encodeURIComponent(token)}`);
  ws.onmessage = (msg) => {
    try {
      onEvent(JSON.parse(msg.data));
    } catch (err) {
      onEvent({ event: "error", message: `Invalid progress event: ${getErrorMessage(err)}` });
    }
  };
  return ws;
}

export function openAgentStream(
  runId: string,
  token: string,
  onEvent: (event: { event: string; status?: string; summary?: string; actions?: unknown[] }) => void
): WebSocket {
  const ws = new WebSocket(`${WS_URL}/agent/stream/${runId}?token=${encodeURIComponent(token)}`);
  ws.onmessage = (msg) => {
    try {
      onEvent(JSON.parse(msg.data));
    } catch (err) {
      onEvent({ event: "error", summary: `Invalid agent event: ${getErrorMessage(err)}` });
    }
  };
  return ws;
}
