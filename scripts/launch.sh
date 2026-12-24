#!/bin/bash
# NSE Pulse — One-Click Launcher (starts Backend + Frontend if not running, opens browser)

PROJECT_DIR="/Users/vinithsai/Desktop/MCP"

# Start FastAPI backend on port 8001 if not already listening
if ! lsof -iTCP:8001 -sTCP:LISTEN -t >/dev/null 2>&1; then
  echo "Starting NSE Pulse backend on http://127.0.0.1:8001 ..."
  cd "$PROJECT_DIR" || exit 1
  nohup env PYTHONPATH=backend backend/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8001 > /tmp/nse-pulse-backend.log 2>&1 &
fi

# Start Next.js frontend on port 3000 if not already listening
if ! lsof -iTCP:3000 -sTCP:LISTEN -t >/dev/null 2>&1; then
  echo "Starting NSE Pulse frontend on http://localhost:3000 ..."
  cd "$PROJECT_DIR" || exit 1
  nohup npm --prefix frontend run dev > /tmp/nse-pulse-frontend.log 2>&1 &
fi

# Wait up to 15s for frontend to respond
for i in $(seq 1 30); do
  if curl -s -o /dev/null http://localhost:3000; then
    break
  fi
  sleep 0.5
done

open "http://localhost:3000"
echo "NSE Pulse is ready at http://localhost:3000"
