# Docker TODO

Docker is optional for this checkout. Local non-Docker setup should work first.

If Docker is added later:

- Add a backend image that installs `backend/requirements.txt`.
- Add the Tesseract OS package if scanned-PDF OCR is required.
- Keep the backend start command as `uvicorn app.main:app --host 0.0.0.0 --port 8000`.
- Pass the same backend env vars from `.env.example`.
- Add health checks against `/health`.
- Add a separate embeddings image for `embeddings/requirements.txt` and `uvicorn main:app --host 0.0.0.0 --port 8001`.
- Add Qdrant only when local container orchestration is intentionally needed; Qdrant Cloud works without Docker.
- Do not bake Supabase service keys, JWT secrets, Groq keys, Google secrets, or Razorpay secrets into images.
