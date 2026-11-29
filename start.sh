#!/usr/bin/env bash
# VoiceFarma start script
# Starts backend and Expo dev server with automatic LAN IP detection and health checks.

set -e

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="${PROJECT_DIR}/backend"
FRONTEND_DIR="${PROJECT_DIR}/frontend"

# 1. Detect LAN IP
LAN_IP=$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || ipconfig getifaddr en2 2>/dev/null || echo "127.0.0.1")

echo "=================================================="
echo "  VoiceFarma.AI — Starting Local Environment"
echo "=================================================="
echo "Detected LAN IP: ${LAN_IP}"

# 2. Check Postgres
if command -v pg_isready >/dev/null 2>&1; then
    if ! pg_isready -h localhost -p 5432 >/dev/null 2>&1; then
        echo "⚠️  Warning: Postgres on localhost:5432 does not seem to be accepting connections."
        echo "   Please make sure PostgreSQL service is running."
    else
        echo "✓ Postgres is running on localhost:5432"
    fi
fi

# 3. Check Python venv
if [ ! -f "${BACKEND_DIR}/.venv/bin/uvicorn" ]; then
    echo "❌ backend/.venv does not exist or uvicorn is missing. Please set up the venv first."
    exit 1
fi

# 4. Update frontend/.env with current LAN IP
echo "EXPO_PUBLIC_API_URL=http://${LAN_IP}:8001" > "${FRONTEND_DIR}/.env"
echo "✓ Updated frontend/.env -> EXPO_PUBLIC_API_URL=http://${LAN_IP}:8001"

# 5. Start Backend if not already running on port 8001
BACKEND_PID=""
if curl -s http://localhost:8001/api/health >/dev/null 2>&1; then
    echo "✓ Backend is already running on port 8001"
else
    echo "Starting FastAPI backend on port 8001..."
    (
        cd "${BACKEND_DIR}"
        DATABASE_URL="postgresql+psycopg://vf_app:vf_app_local@localhost:5432/vf_db" \
        .venv/bin/uvicorn server:app --host 0.0.0.0 --port 8001 > "${PROJECT_DIR}/backend.log" 2>&1
    ) &
    BACKEND_PID=$!

    # Wait for backend to be ready (up to 15s)
    READY=0
    for i in {1..15}; do
        if curl -s http://localhost:8001/api/health >/dev/null 2>&1; then
            READY=1
            break
        fi
        sleep 1
    done

    if [ $READY -eq 1 ]; then
        echo "✓ Backend started successfully (PID: ${BACKEND_PID})"
    else
        echo "❌ Backend failed to start. Check backend.log:"
        tail -n 20 "${PROJECT_DIR}/backend.log"
        exit 1
    fi
fi

# 6. Verify Health
HEALTH=$(curl -s http://localhost:8001/api/health || echo "{}")
echo "✓ Backend Health: ${HEALTH}"
echo "✓ Backend LAN URL: http://${LAN_IP}:8001"
echo "=================================================="
echo "📌 IMPORTANT CONNECTION TIPS FOR EXPO GO:"
echo "1. Your phone and Mac must reach each other over the network."
echo "2. On university / corporate Wi-Fi (like IIIT-B), client isolation is"
echo "   often enabled, preventing phone-to-laptop direct connections."
echo "   👉 FIX: Connect your laptop to your PHONE'S MOBILE HOTSPOT,"
echo "      or run: ./start.sh --tunnel"
echo "3. Ensure macOS Firewall allows incoming connections on port 8081 & 8001."
echo "=================================================="

# Cleanup function on script exit
cleanup() {
    if [ -n "${BACKEND_PID}" ]; then
        echo "Stopping backend (PID: ${BACKEND_PID})..."
        kill "${BACKEND_PID}" 2>/dev/null || true
    fi
}
trap cleanup EXIT INT TERM

# 7. Start Expo dev server
cd "${FRONTEND_DIR}"
echo "Starting Expo Metro bundler..."
# If user provided arguments (e.g. --tunnel, -c), pass them along
if [ $# -gt 0 ]; then
    npx expo start "$@"
else
    echo "starting npx expo start --go -c"
    npx expo start --go -c
    
fi
