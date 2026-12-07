#!/usr/bin/env bash
# Start the API (8000) and web app (5173) on macOS / Linux, then run the smoke test.
#   bash scripts/start.sh            API_PORT=8010 WEB_PORT=5180 bash scripts/start.sh
set -euo pipefail
cd "$(dirname "$0")/.."
API_PORT=${API_PORT:-8000}; WEB_PORT=${WEB_PORT:-5173}
PY=.venv/bin/python; [ -x "$PY" ] || PY=python3

# Vite allows one dev server per project folder (any port) — report a running one clearly.
if pgrep -f "$PWD/apps/web.*vite" >/dev/null 2>&1; then
  echo "A web dev server for this project is already running: $(pgrep -f "$PWD/apps/web.*vite" | tr '\n' ' ')— stop it first (kill <PID>)."; exit 1
fi
export PLATFORM_CORS_ORIGINS="http://localhost:$WEB_PORT,http://127.0.0.1:$WEB_PORT"
"$PY" -m uvicorn apps.api.main:app --port "$API_PORT" & API_PID=$!
(cd apps/web && VITE_API_URL="http://localhost:$API_PORT" npm run dev -- --port "$WEB_PORT" --strictPort) & WEB_PID=$!
trap 'kill $API_PID $WEB_PID 2>/dev/null' EXIT INT TERM

"$PY" scripts/smoke_test.py --api "http://localhost:$API_PORT" --web "http://localhost:$WEB_PORT"
echo; echo "Open http://localhost:$WEB_PORT  -  press Ctrl+C to stop both servers."
wait $API_PID
