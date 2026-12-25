#!/bin/bash
# Start NSE Pulse FastAPI backend (:8001) + Cloudflare Tunnel (api.optionsstrategies.in)
PROJECT_DIR="/Users/vinithsai/Desktop/MCP"
cd "$PROJECT_DIR" || exit 1

if ! lsof -iTCP:8001 -sTCP:LISTEN -t >/dev/null 2>&1; then
  echo "Starting FastAPI backend on http://127.0.0.1:8001 ..."
  nohup env PYTHONPATH=backend backend/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8001 > /tmp/nse-pulse-backend.log 2>&1 &
  sleep 2
fi

echo "Starting Cloudflare Tunnel -> https://api.optionsstrategies.in ..."
exec cloudflared tunnel run nse-pulse
