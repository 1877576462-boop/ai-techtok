#!/bin/zsh
# Daily AI TechTok local runner (called by macOS launchd at 10:00 AM sharp).
# Waits for network after wake, skips if today already pushed, generates cards,
# syncs to GitHub Pages (best-effort), and sends full-text + Douyin link to WeChat.

set -euo pipefail

PROJECT_DIR="/Users/Admin/Documents/qq/ai-techtok"
LOG_DIR="$PROJECT_DIR/logs"
mkdir -p "$LOG_DIR"
LOG_FILE="$LOG_DIR/daily.log"

log() {
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" >> "$LOG_FILE"
}

log "=== Daily runner started ==="

# Load .env safely if present (only needed here for optional GITHUB_PUSH_TOKEN / SITE_URL)
if [ -f "$PROJECT_DIR/.env" ]; then
  set -a
  source "$PROJECT_DIR/.env"
  set +a
fi

# Wait up to 60s for network connectivity (handles wake-from-sleep Wi-Fi reconnect)
NET_OK=0
for i in 1 2 3 4 5 6; do
  if /usr/bin/curl -sfI --max-time 5 https://www.pushplus.plus >/dev/null 2>&1 || \
     /usr/bin/curl -sfI --max-time 5 https://api.aixluv.com >/dev/null 2>&1; then
    NET_OK=1
    break
  fi
  log "Waiting for network (attempt $i/6)..."
  sleep 10
done

if [ "$NET_OK" -ne 1 ]; then
  log "[error] Network unavailable after 60s, aborting."
  exit 1
fi

cd "$PROJECT_DIR"
TODAY="$(TZ=Asia/Shanghai date +'%Y-%m-%d')"

# Skip if today's briefing is already generated locally
if [ -f "$PROJECT_DIR/docs/data/${TODAY}.json" ]; then
  log "Briefing for ${TODAY} already exists locally. Skipping."
  exit 0
fi

# Generate today's cards (also checks remote SITE_URL so we never duplicate)
if ! /usr/bin/python3 "$PROJECT_DIR/scripts/generate.py" --skip-if-today-done --no-push >> "$LOG_FILE" 2>&1; then
  log "[error] Generator failed."
  exit 1
fi

# If skipped due to remote already done, stop here
if [ ! -f "$PROJECT_DIR/docs/data/${TODAY}.json" ]; then
  log "Skipped because remote already published ${TODAY}."
  exit 0
fi

# Best-effort sync docs/data/ to GitHub Pages so Douyin link has today's data
PUSHED_GH=0
git add docs/data/ >> "$LOG_FILE" 2>&1 || true
if ! git diff --staged --quiet; then
  git commit -m "chore: daily AI briefing ${TODAY}" >> "$LOG_FILE" 2>&1 || true
fi

if [ -n "${GITHUB_PUSH_TOKEN:-}" ] && [ -n "${GITHUB_OWNER:-}" ]; then
  AUTH_B64="$(printf '%s:%s' "$GITHUB_OWNER" "$GITHUB_PUSH_TOKEN" | /usr/bin/base64)"
  if git -c "http.extraHeader=Authorization: Basic ${AUTH_B64}" pull --rebase origin main >> "$LOG_FILE" 2>&1 && \
     git -c "http.extraHeader=Authorization: Basic ${AUTH_B64}" push origin main >> "$LOG_FILE" 2>&1; then
    PUSHED_GH=1
    log "Synced ${TODAY} to GitHub Pages via token."
  else
    log "[warn] Authenticated git push failed; will still send WeChat push."
  fi
else
  if git pull --rebase origin main >> "$LOG_FILE" 2>&1 && git push origin main >> "$LOG_FILE" 2>&1; then
    PUSHED_GH=1
    log "Synced ${TODAY} to GitHub Pages."
  else
    log "[warn] git push skipped (no token/credentials); WeChat full-text push will still send."
  fi
fi

# Give GitHub Pages 30s to rebuild if we just pushed
if [ "$PUSHED_GH" -eq 1 ]; then
  sleep 30
fi

# Send full-text + Douyin link to WeChat
if /usr/bin/python3 "$PROJECT_DIR/scripts/generate.py" --push-only >> "$LOG_FILE" 2>&1; then
  log "=== WeChat push sent successfully for ${TODAY} ==="
else
  log "[error] WeChat push failed."
  exit 1
fi
