"use client";

import { useCallback, useRef, useState } from "react";
import { Upload, CheckCircle, AlertCircle, Loader2 } from "lucide-react";
import { getDocumentStatus, uploadDocument, openIngestionStream, getErrorMessage } from "@/lib/api";

type Stage = "idle" | "uploading" | "processing" | "indexed" | "failed";

interface UploadZoneProps {
  token: string;
  onComplete?: (docId: string) => void;
}

export function UploadZone({ token, onComplete }: UploadZoneProps) {
  const [stage, setStage] = useState<Stage>("idle");
  const [message, setMessage] = useState("");
  const [dragOver, setDragOver] = useState(false);
  const [selectedFileName, setSelectedFileName] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  const handleFile = useCallback(
    async (file: File) => {
      setSelectedFileName(file.name);
      if (!token) {
        setStage("failed");
        setMessage("Not logged in. Please sign in again.");
        return;
      }

      const lowerName = file.name.toLowerCase();
      const isTxt = lowerName.endsWith(".txt") || file.type === "text/plain";
      const isPdf = lowerName.endsWith(".pdf") || file.type === "application/pdf";
      if (!isTxt && !isPdf) {
        setStage("failed");
        setMessage("Upload failed: choose a WhatsApp .txt export or a PDF.");
        return;
      }

      setStage("uploading");
      setMessage(`Uploading ${file.name}...`);

      try {
        const { doc_id } = await uploadDocument(file, token);
        setStage("processing");
        setMessage("Upload accepted");

        let streamFinished = false;
        let fallbackStarted = false;

        const finishFromDocumentStatus = async () => {
          for (let attempt = 0; attempt < 60; attempt += 1) {
            try {
              const document = await getDocumentStatus(doc_id, token);
              if (document.status === "indexed") {
                streamFinished = true;
                setStage("indexed");
                setMessage("Indexed successfully");
                onComplete?.(doc_id);
                return;
              }
              if (document.status === "failed") {
                streamFinished = true;
                setStage("failed");
                setMessage("Upload failed: indexing did not complete. Choose the file again to retry.");
                return;
              }
            } catch (statusError: unknown) {
              streamFinished = true;
              setStage("failed");
              setMessage(`Upload accepted, but document status could not be checked: ${getErrorMessage(statusError)}`);
              return;
            }

            await new Promise((resolve) => window.setTimeout(resolve, 2000));
          }

          if (!streamFinished) {
            setStage("failed");
            setMessage("Upload accepted, but indexing did not finish within two minutes. Refresh the page to check its status.");
          }
        };

        const startStatusFallback = () => {
          if (streamFinished || fallbackStarted) return;
          fallbackStarted = true;
          setStage("processing");
          setMessage("Progress stream unavailable. Checking document status...");
          void finishFromDocumentStatus();
        };

        const ws = openIngestionStream(doc_id, token, (evt) => {
          if (evt.event === "status") {
            const labels: Record<string, string> = {
              processing: "Upload accepted",
              parsing: "Parsing document...",
              chunking: "Chunking text...",
              embedding: "Embedding chunks...",
              indexing: "Indexing vectors...",
              indexed: "Indexed successfully",
              failed: evt.message ?? "Indexing failed.",
            };
            setMessage(labels[evt.status ?? ""] ?? evt.message ?? evt.status ?? "");
          }
          if (evt.event === "done") {
            streamFinished = true;
            ws.close();
            if (evt.status === "indexed") {
              setStage("indexed");
              onComplete?.(doc_id);
            } else {
              setStage("failed");
              setMessage(evt.message ?? "Indexing failed. Please try again.");
            }
          }
          if (evt.event === "error") {
            streamFinished = true;
            ws.close();
            setStage("failed");
            setMessage(evt.message ?? "An error occurred during indexing.");
          }
        });
        ws.onerror = startStatusFallback;
        ws.onclose = startStatusFallback;
      } catch (err: unknown) {
        setStage("failed");
        setMessage(`Upload failed: ${getErrorMessage(err, "Unexpected upload error")}`);
      } finally {
        if (inputRef.current) inputRef.current.value = "";
      }
    },
    [token, onComplete]
  );

  const onDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setDragOver(false);
      const file = e.dataTransfer.files[0];
      if (file) handleFile(file);
    },
    [handleFile]
  );

  const onInputChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const file = e.target.files?.[0];
      if (file) handleFile(file);
    },
    [handleFile]
  );

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setDragOver(true);
      }}
      onDragLeave={() => setDragOver(false)}
      onDrop={onDrop}
      style={{
        ...styles.zone,
        ...(dragOver ? styles.zoneActive : {}),
        ...(stage === "failed" ? styles.zoneFailed : {}),
        ...(stage === "indexed" ? styles.zoneDone : {}),
      }}
    >
      {stage === "idle" || stage === "indexed" || stage === "failed" ? (
        <>
          {stage === "indexed" ? (
            <CheckCircle size={40} style={styles.doneIcon} />
          ) : stage === "failed" ? (
            <AlertCircle size={40} style={styles.errorIcon} />
          ) : (
            <Upload size={40} style={styles.uploadIcon} />
          )}
          <p style={stage === "failed" ? styles.errorText : styles.primaryText}>
            {stage === "indexed" ? "Document indexed!" : stage === "failed" ? message : "Drop a WhatsApp export or PDF here"}
          </p>
          <p style={styles.secondaryText}>or click to browse (.txt, .pdf - max 20MB)</p>
          {selectedFileName && <p style={styles.selectedFile}>Selected: {selectedFileName}</p>}
          <button
            type="button"
            onClick={() => inputRef.current?.click()}
            style={styles.button}
          >
            Choose file
          </button>
          <input
            ref={inputRef}
            type="file"
            accept=".txt,.pdf,text/plain,application/pdf"
            onChange={onInputChange}
            style={styles.hiddenInput}
          />
        </>
      ) : (
        <>
          <Loader2 size={32} style={styles.uploadIcon} />
          <p style={styles.primaryText}>{message}</p>
        </>
      )}
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  zone: {
    border: "2px dashed #3a3a3a",
    borderRadius: 10,
    padding: "44px 28px",
    minHeight: 220,
    display: "flex",
    flexDirection: "column",
    alignItems: "center",
    justifyContent: "center",
    textAlign: "center",
    background: "#141414",
    transition: "border-color 120ms ease, background 120ms ease",
  },
  zoneActive: {
    borderColor: "#60a5fa",
    background: "#0f172a",
  },
  zoneFailed: {
    borderColor: "#f8717144",
    background: "#1f1111",
  },
  zoneDone: {
    borderColor: "#4ade8044",
    background: "#101b14",
  },
  uploadIcon: {
    color: "#9e9688",
    marginBottom: 12,
  },
  doneIcon: {
    color: "#4ade80",
    marginBottom: 12,
  },
  errorIcon: {
    color: "#f87171",
    marginBottom: 12,
  },
  primaryText: {
    margin: "0 0 6px",
    color: "#e8e3da",
    fontSize: 14,
    fontWeight: 600,
  },
  errorText: {
    margin: "0 0 6px",
    color: "#fca5a5",
    fontSize: 14,
    fontWeight: 600,
    lineHeight: 1.5,
  },
  secondaryText: {
    margin: 0,
    color: "#9e9688",
    fontSize: 12,
  },
  selectedFile: {
    margin: "10px 0 0",
    color: "#b5afa5",
    fontSize: 12,
    overflowWrap: "anywhere",
  },
  button: {
    marginTop: 18,
    border: "1px solid #3a3a3a",
    borderRadius: 7,
    background: "#e8d5b0",
    color: "#0d0d0d",
    padding: "9px 16px",
    fontSize: 13,
    fontWeight: 700,
    cursor: "pointer",
  },
  hiddenInput: {
    display: "none",
  },
};
