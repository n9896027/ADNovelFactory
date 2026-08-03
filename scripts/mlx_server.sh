#!/bin/bash
# ADNovelFactory local MLX OpenAI-compatible server helper.
#
# Usage:
#   scripts/mlx_server.sh start [model_path]
#   scripts/mlx_server.sh stop
#   scripts/mlx_server.sh restart [model_path]
#   scripts/mlx_server.sh status
#   scripts/mlx_server.sh logs
#
# Set the model with MLX_MODEL or the optional start/restart argument.

set -euo pipefail

APP_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
MLX_BIN="${MLX_BIN:-$HOME/.mlx-env/bin/mlx_lm.server}"
MLX_MODEL="${MLX_MODEL:-${2:-}}"
MLX_HOST="${MLX_HOST:-127.0.0.1}"
MLX_PORT="${MLX_PORT:-8080}"
LOG_DIR="$HOME/ADNovelFactory/logs"
LOG="$LOG_DIR/mlx_server.log"
PIDFILE="$LOG_DIR/mlx_server.pid"
PLIST="$HOME/Library/LaunchAgents/com.adnovelfactory.mlx.plist"
LABEL="com.adnovelfactory.mlx"

mkdir -p "$LOG_DIR"

running() {
  [[ -f "$PIDFILE" ]] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null
}

http_ready() {
  curl -s --max-time 5 "http://$MLX_HOST:$MLX_PORT/v1/models" >/dev/null 2>&1
}

launchd_running() {
  launchctl print "gui/$(id -u)/$LABEL" >/dev/null 2>&1
}

start() {
  if http_ready; then
    echo "MLX server already responding: http://$MLX_HOST:$MLX_PORT/v1"
    curl -s --max-time 5 "http://$MLX_HOST:$MLX_PORT/v1/models" || true
    exit 0
  fi
  if [[ -f "$PLIST" ]]; then
    launchctl bootout "gui/$(id -u)" "$PLIST" >/dev/null 2>&1 || true
    launchctl bootstrap "gui/$(id -u)" "$PLIST"
    echo "MLX server requested through launchd: $LABEL"
    sleep 3
    status
    exit 0
  fi
  if running; then
    echo "MLX server already running: PID $(cat "$PIDFILE"), http://$MLX_HOST:$MLX_PORT/v1"
    exit 0
  fi
  if [[ ! -x "$MLX_BIN" ]]; then
    echo "Missing $MLX_BIN" >&2
    echo "Install once: uv venv ~/.mlx-env --python 3.12 && source ~/.mlx-env/bin/activate && uv pip install mlx mlx-lm" >&2
    exit 1
  fi
  if [[ -z "$MLX_MODEL" ]]; then
    echo "Missing model path." >&2
    echo "Use: MLX_MODEL=/path/to/model $0 start" >&2
    echo "  or: $0 start /path/to/model" >&2
    exit 1
  fi
  if [[ ! -d "$MLX_MODEL" ]]; then
    echo "Model directory not found: $MLX_MODEL" >&2
    exit 1
  fi
  echo "Starting MLX server"
  echo "model=$MLX_MODEL"
  echo "endpoint=http://$MLX_HOST:$MLX_PORT/v1"
  nohup "$MLX_BIN" --model "$MLX_MODEL" --host "$MLX_HOST" --port "$MLX_PORT" \
    >> "$LOG" 2>&1 &
  echo $! > "$PIDFILE"
  echo "Started PID $(cat "$PIDFILE"). Log: $LOG"
}

stop() {
  if [[ -f "$PLIST" ]] && launchd_running; then
    launchctl bootout "gui/$(id -u)" "$PLIST"
    echo "MLX launchd service stopped: $LABEL"
  fi
  if running; then
    kill "$(cat "$PIDFILE")"
    rm -f "$PIDFILE"
    echo "MLX server stopped"
  else
    rm -f "$PIDFILE" 2>/dev/null || true
    echo "MLX server is not running"
  fi
}

status() {
  if http_ready; then
    echo "RUNNING: http://$MLX_HOST:$MLX_PORT/v1"
    curl -s --max-time 8 "http://$MLX_HOST:$MLX_PORT/v1/models" || true
  elif launchd_running; then
    echo "STARTING/RUNNING under launchd but HTTP not ready yet: $LABEL"
    launchctl print "gui/$(id -u)/$LABEL" | sed -n '1,45p'
  elif running; then
    echo "RUNNING by pidfile: PID $(cat "$PIDFILE"), http://$MLX_HOST:$MLX_PORT/v1 (HTTP not ready)"
  else
    echo "STOPPED"
  fi
}

case "${1:-}" in
  start) start ;;
  stop) stop ;;
  restart) stop; sleep 1; start ;;
  status) status ;;
  logs) tail -f "$LOG" ;;
  *)
    echo "Usage: $0 {start|stop|restart|status|logs} [model_path]"
    echo "Project: $APP_ROOT"
    exit 1
    ;;
esac
