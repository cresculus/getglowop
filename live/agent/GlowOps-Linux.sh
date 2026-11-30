#!/bin/bash
# GlowOps agent for Linux. Reports this machine to one business.
# Installs a systemd timer when you pass install. Root installs it for the machine.
# A normal user installs it for that login only.
set -euo pipefail

if [ "$(uname -s)" != "Linux" ]; then
  echo "This agent runs on Linux. Windows uses GlowOpsAgent.exe. macOS uses GlowOps-Mac.sh." >&2
  exit 1
fi

URL="${GLOWOPS_URL:-https://getglowop.com}"
KEY="${GLOWOPS_JOIN_KEY:-}"
PASS="${GLOWOPS_JOIN_PASSWORD:-}"
MODE="once"
if [ "$(id -u)" -eq 0 ]; then
  CONF="/etc/glowops/agent.env"
  INSTALL_DIR="/usr/local/lib/glowops"
else
  CONF="${HOME}/.config/glowops/agent.env"
  INSTALL_DIR="${HOME}/.local/lib/glowops"
fi

usage() {
  echo "Usage: GlowOps-Linux.sh install --key JOIN_KEY --password JOIN_PASSWORD [--url https://getglowop.com]"
  echo "       GlowOps-Linux.sh once --key JOIN_KEY --password JOIN_PASSWORD"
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

read_dmi() {
  local f="$1"
  if [ -r "$f" ]; then
    tr -d '\000' < "$f" | head -n 1 | tr -d '\n'
  fi
}

HOST="$(hostname -s)"
OSNAME="Linux"
OSVER=""
if [ -r /etc/os-release ]; then
  OSNAME="$(awk -F= '/^NAME=/{gsub(/"/,"",$2); print $2; exit}' /etc/os-release)"
  OSVER="$(awk -F= '/^VERSION_ID=/{gsub(/"/,"",$2); print $2; exit}' /etc/os-release)"
fi
[ -n "$OSNAME" ] || OSNAME="Linux"
VENDOR="$(read_dmi /sys/class/dmi/id/sys_vendor)"
MODEL="$(read_dmi /sys/class/dmi/id/product_name)"
SERIAL="$(read_dmi /sys/class/dmi/id/product_serial)"
CHASSIS="$(read_dmi /sys/class/dmi/id/chassis_type)"
CLASS="desktop"
case "$CHASSIS" in
  8|9|10|14) CLASS="laptop" ;;
esac
case "$MODEL" in
  *Book*|*Laptop*|*Notebook*) CLASS="laptop" ;;
esac
NOW="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
ID="$(json_escape "${SERIAL:-$HOST}")"
[ "$ID" = "None" ] && ID="$(json_escape "$HOST")"
[ -z "$SERIAL" ] || [ "$SERIAL" = "None" ] && SERIAL=""

DEVICE="$(cat <<EOF
{"id":"${ID}","deviceName":"$(json_escape "$HOST")","manufacturer":"$(json_escape "$VENDOR")","model":"$(json_escape "$MODEL")","serialNumber":"$(json_escape "$SERIAL")","operatingSystem":"$(json_escape "$OSNAME")","osVersion":"$(json_escape "$OSVER")","deviceClass":"${CLASS}","lastSyncDateTime":"${NOW}"}
EOF
)"

post() {
  curl -fsS -X POST "${URL%/}$1" \
    -H "Content-Type: application/json" \
    -H "User-Agent: GlowOpsAgent-Linux/0.1.0" \
    --data "$2"
}

post "/api/agent/join" "{\"joinKey\":\"$(json_escape "$KEY")\",\"joinPassword\":\"$(json_escape "$PASS")\",\"hostname\":\"$(json_escape "$HOST")\",\"platform\":\"$(json_escape "$OSNAME") ${OSVER}\"}" >/dev/null
post "/api/agent/heartbeat" "{\"joinKey\":\"$(json_escape "$KEY")\",\"joinPassword\":\"$(json_escape "$PASS")\",\"agentId\":\"${ID}\",\"hostname\":\"$(json_escape "$HOST")\",\"version\":\"0.1.0-linux\",\"platform\":\"$(json_escape "$OSNAME") ${OSVER}\",\"sentAt\":\"${NOW}\"}" >/dev/null
post "/api/ingest" "{\"source\":\"agent\",\"mode\":\"inventory\",\"joinKey\":\"$(json_escape "$KEY")\",\"joinPassword\":\"$(json_escape "$PASS")\",\"devices\":[${DEVICE}]}" >/dev/null
echo "Reported ${HOST} as ${OSNAME} ${OSVER}."

if [ "$MODE" = "install" ]; then
  mkdir -p "$INSTALL_DIR" "$(dirname "$CONF")"
  cp "$0" "${INSTALL_DIR}/GlowOps-Linux.sh"
  chmod 755 "${INSTALL_DIR}/GlowOps-Linux.sh"
  umask 077
  printf 'GLOWOPS_URL=%q\nGLOWOPS_JOIN_KEY=%q\nGLOWOPS_JOIN_PASSWORD=%q\n' "$URL" "$KEY" "$PASS" > "$CONF"
  chmod 600 "$CONF"
  UNIT_DIR="/etc/systemd/system"
  SYSTEMCTL=(systemctl)
  if [ "$(id -u)" -ne 0 ]; then
    UNIT_DIR="${HOME}/.config/systemd/user"
    SYSTEMCTL=(systemctl --user)
    mkdir -p "$UNIT_DIR"
  fi
  cat > "${UNIT_DIR}/glowops-agent.service" <<EOF
[Unit]
Description=GlowOps agent

[Service]
Type=oneshot
ExecStart=${INSTALL_DIR}/GlowOps-Linux.sh once
EOF
  cat > "${UNIT_DIR}/glowops-agent.timer" <<EOF
[Unit]
Description=GlowOps agent every 15 minutes

[Timer]
OnBootSec=1min
OnUnitActiveSec=15min
Persistent=true

[Install]
WantedBy=timers.target
EOF
  "${SYSTEMCTL[@]}" daemon-reload
  "${SYSTEMCTL[@]}" enable --now glowops-agent.timer
  echo "Installed. This Linux machine reports every 15 minutes."
fi
