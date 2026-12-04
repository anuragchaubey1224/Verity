#!/usr/bin/env bash
# Entrypoint for the Hugging Face Space: migrate -> celery worker + uvicorn.
# The API is the primary service; a Redis/Celery failure must not take auth and
# other API routes offline.
set -euo pipefail

echo "[start] applying database migrations..."
# Retry briefly for a waking Neon compute, then fail fast. Booting against a
# stale schema is worse than a visible startup error.
for attempt in 1 2 3; do
  if alembic upgrade head; then
    break
  fi
  if [ "$attempt" -eq 3 ]; then
    echo "[start] FATAL: alembic upgrade failed after 3 attempts" >&2
    exit 1
  fi
  echo "[start] migration attempt $attempt failed — retrying in 5s..."
  sleep 5
done

echo "[start] launching Celery worker (solo pool)..."
celery -A backend.workers.celery_app worker --loglevel=info -P solo &
CELERY_PID=$!

echo "[start] launching Uvicorn on :7860..."
uvicorn main:app --host 0.0.0.0 --port 7860 &
UVICORN_PID=$!

shutdown() {
  echo "[start] shutting down..."
  kill -TERM "$CELERY_PID" "$UVICORN_PID" 2>/dev/null || true
}
trap shutdown TERM INT

# Keep the API available if the optional background worker exits. The worker
# can fail independently, for example when the Redis quota is exhausted.
set +e
wait "$UVICORN_PID"
EXIT_CODE=$?
set -e

echo "[start] Uvicorn exited (code=$EXIT_CODE) — stopping container" >&2
shutdown
wait || true
exit 1
