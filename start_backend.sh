
#!/usr/bin/env bash

set -e

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="${PROJECT_DIR}/backend"
PORT=8001

echo "=========================================="
echo "       VoiceFarma - Backend"
echo "=========================================="

# Stop existing process on port 8001
PIDS=$(lsof -ti tcp:${PORT} 2>/dev/null || true)

if [ -n "$PIDS" ]; then
    echo "Stopping existing backend on port ${PORT}..."
    kill $PIDS 2>/dev/null || true

    sleep 2

    # Force kill if still running
    PIDS=$(lsof -ti tcp:${PORT} 2>/dev/null || true)
    if [ -n "$PIDS" ]; then
        kill -9 $PIDS 2>/dev/null || true
    fi

    echo "✓ Existing backend stopped."
else
    echo "No existing backend running."
fi

# Check PostgreSQL
if command -v pg_isready >/dev/null 2>&1; then
    if pg_isready -h localhost -p 5432 >/dev/null 2>&1; then
        echo "✓ PostgreSQL running."
    else
        echo "⚠ PostgreSQL is not running!"
    fi
fi

# Check virtual environment
if [ ! -f "${BACKEND_DIR}/.venv/bin/uvicorn" ]; then
    echo "ERROR: Uvicorn not found in backend/.venv"
    exit 1
fi

echo ""
echo "Starting FastAPI..."
echo "URL: http://localhost:${PORT}"
echo "Docs: http://localhost:${PORT}/docs"
echo "=========================================="
echo "Backend logs will appear below."
echo "Press Ctrl+C to stop."
echo ""

cd "${BACKEND_DIR}"

exec "${BACKEND_DIR}/.venv/bin/uvicorn" \
    server:app \
    --host 0.0.0.0 \
    --port ${PORT} \
    --reload
