#!/bin/bash
# GlowOps agent for macOS. Reports this Mac to one business.
# iPhone and iPad cannot run this. Apple does not allow a background agent
# of this kind on iOS. Those devices are read from Intune.
set -euo pipefail

if [ "$(uname -s)" != "Darwin" ]; then
  echo "This agent runs on macOS. Windows uses GlowOpsAgent.exe." >&2
  exit 1
fi

URL="${GLOWOPS_URL:-https://getglowop.com}"
KEY="${GLOWOPS_JOIN_KEY:-}"
PASS="${GLOWOPS_JOIN_PASSWORD:-}"
CONF="${HOME}/Library/Application Support/GlowOps/agent.env"
INSTALL_DIR="${HOME}/Library/Application Support/GlowOps"
MODE="once"

usage() {
  echo "Usage: GlowOps-Mac.sh install --key JOIN_KEY --password JOIN_PASSWORD [--url https://getglowop.com]"
  echo "       GlowOps-Mac.sh once --key JOIN_KEY --password JOIN_PASSWORD"
}

while [ $# -gt 0 ]; do
  case "$1" in
    install|once) MODE="$1"; shift ;;
    --url) URL="$2"; shift 2 ;;
    --key) KEY="$2"; shift 2 ;;
    --password) PASS="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 1 ;;
  esac
done

if [ -z "$KEY" ] || [ -z "$PASS" ]; then
  if [ -f "$CONF" ]; then
    # shellcheck disable=SC1090
    . "$CONF"
    URL="${GLOWOPS_URL:-$URL}"
    KEY="${GLOWOPS_JOIN_KEY:-}"
    PASS="${GLOWOPS_JOIN_PASSWORD:-}"
  fi
fi
if [ -z "$KEY" ] || [ -z "$PASS" ]; then
  echo "A join key and password from Enroll are required." >&2
  usage
  exit 1
fi

json_escape() {
  printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g'
}

NAME="$(scutil --get ComputerName 2>/dev/null || hostname -s)"
HOST="$(hostname -s)"
OSVER="$(sw_vers -productVersion)"
SERIAL="$(system_profiler SPHardwareDataType 2>/dev/null | awk -F': ' '/Serial Number/{print $2; exit}')"
MODEL="$(system_profiler SPHardwareDataType 2>/dev/null | awk -F': ' '/Model Name/{print $2; exit}')"
CHIP="$(system_profiler SPHardwareDataType 2>/dev/null | awk -F': ' '/Chip/{print $2; exit}')"
if [ -z "$CHIP" ]; then
  CHIP="$(system_profiler SPHardwareDataType 2>/dev/null | awk -F': ' '/Processor Name/{print $2; exit}')"
fi
CLASS="desktop"
case "$MODEL" in
  *Book*) CLASS="laptop" ;;
esac
BATT=""
if ioreg -rn AppleSmartBattery >/dev/null 2>&1; then
  MAX="$(ioreg -rn AppleSmartBattery | awk -F'= ' '/"MaxCapacity"/{gsub(/ /,"",$2); print $2; exit}')"
  DESIGN="$(ioreg -rn AppleSmartBattery | awk -F'= ' '/"DesignCapacity"/{gsub(/ /,"",$2); print $2; exit}')"
  if [ -n "${MAX:-}" ] && [ -n "${DESIGN:-}" ] && [ "$DESIGN" -gt 0 ] 2>/dev/null; then
    BATT=$(( MAX * 100 / DESIGN ))
  fi
fi
NOW="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
ID="$(json_escape "${SERIAL:-$HOST}")"
BATT_JSON="null"
if [ -n "$BATT" ]; then
  BATT_JSON="$BATT"
fi

DEVICE="$(cat <<EOF
{"id":"${ID}","deviceName":"$(json_escape "$NAME")","manufacturer":"Apple","model":"$(json_escape "$MODEL")","serialNumber":"$(json_escape "$SERIAL")","operatingSystem":"macOS","osVersion":"$(json_escape "$OSVER")","deviceClass":"${CLASS}","batteryHealthPercent":${BATT_JSON},"lastSyncDateTime":"${NOW}","userPrincipalName":"$(json_escape "${USER:-}")","healthNotes":"$(json_escape "$CHIP")"}
EOF
)"

post() {
  curl -fsS -X POST "${URL%/}$1" \
    -H "Content-Type: application/json" \
    -H "User-Agent: GlowOpsAgent-Mac/0.1.0" \
    --data "$2"
}

post "/api/agent/join" "{\"joinKey\":\"$(json_escape "$KEY")\",\"joinPassword\":\"$(json_escape "$PASS")\",\"hostname\":\"$(json_escape "$HOST")\",\"platform\":\"macOS ${OSVER}\"}" >/dev/null
post "/api/agent/heartbeat" "{\"joinKey\":\"$(json_escape "$KEY")\",\"joinPassword\":\"$(json_escape "$PASS")\",\"agentId\":\"${ID}\",\"hostname\":\"$(json_escape "$HOST")\",\"version\":\"0.1.0-mac\",\"platform\":\"macOS ${OSVER}\",\"sentAt\":\"${NOW}\"}" >/dev/null
post "/api/ingest" "{\"source\":\"agent\",\"mode\":\"inventory\",\"joinKey\":\"$(json_escape "$KEY")\",\"joinPassword\":\"$(json_escape "$PASS")\",\"devices\":[${DEVICE}]}" >/dev/null
echo "Reported ${NAME} (${SERIAL:-no serial}) as macOS ${OSVER}."

if [ "$MODE" = "install" ]; then
  mkdir -p "$INSTALL_DIR"
  cp "$0" "${INSTALL_DIR}/GlowOps-Mac.sh"
  chmod 700 "${INSTALL_DIR}/GlowOps-Mac.sh"
  umask 077
  printf 'GLOWOPS_URL=%q\nGLOWOPS_JOIN_KEY=%q\nGLOWOPS_JOIN_PASSWORD=%q\n' "$URL" "$KEY" "$PASS" > "$CONF"
  chmod 600 "$CONF"
  PLIST="${HOME}/Library/LaunchAgents/com.glowops.agent.plist"
  mkdir -p "${HOME}/Library/LaunchAgents"
  cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.glowops.agent</string>
  <key>ProgramArguments</key>
  <array>
    <string>${INSTALL_DIR}/GlowOps-Mac.sh</string>
    <string>once</string>
  </array>
  <key>StartInterval</key><integer>900</integer>
  <key>RunAtLoad</key><true/>
</dict>
</plist>
EOF
  launchctl bootout "gui/$(id -u)/com.glowops.agent" >/dev/null 2>&1 || true
  launchctl bootstrap "gui/$(id -u)" "$PLIST" || launchctl load "$PLIST"
  echo "Installed. This Mac reports every 15 minutes while this user is logged in."
fi
