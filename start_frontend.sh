
#!/usr/bin/env bash

set -e

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FRONTEND_DIR="${PROJECT_DIR}/frontend"
PORT=8081

echo "=========================================="
echo "       VoiceFarma - Frontend"
echo "=========================================="

# Stop existing Expo/Metro process
PIDS=$(lsof -ti tcp:${PORT} 2>/dev/null || true)

if [ -n "$PIDS" ]; then
    echo "Stopping existing frontend on port ${PORT}..."
    kill $PIDS 2>/dev/null || true

    sleep 2

    PIDS=$(lsof -ti tcp:${PORT} 2>/dev/null || true)
    if [ -n "$PIDS" ]; then
        kill -9 $PIDS 2>/dev/null || true
    fi

    echo "✓ Existing frontend stopped."
else
    echo "No existing frontend running."
fi

# Check frontend directory
if [ ! -d "${FRONTEND_DIR}" ]; then
    echo "ERROR: frontend directory not found."
    exit 1
fi

if [ ! -d "${FRONTEND_DIR}/node_modules" ]; then
    echo "ERROR: node_modules not found. Run npm install first."
    exit 1
fi

echo ""
echo "Starting Expo..."
echo "Metro port: ${PORT}"
echo "=========================================="
echo "Frontend logs will appear below."
echo "Press Ctrl+C to stop."
echo ""

cd "${FRONTEND_DIR}"

npm run start -- --lan
