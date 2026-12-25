#!/usr/bin/env bash
# Ultron as an always-on server on a Linux machine with no screen (systemd).
#
# The phone app and other computers of the owner reach it through Tailscale; the
# server itself listens on 127.0.0.1 only. It runs as its own user, `ultron`, with
# no sudo and no Docker access, and in server mode (ULTRON_SERVER_MODE=1): every
# caller needs its device key, even from this machine, and the agent API that can
# run shell commands is not served.
#
# Usage (as root):
#   install-ultron-server.sh install   create the user, fetch the code, start the service (again: update)
#   install-ultron-server.sh pair NAME KIND   pair a device (mac, android, linux, windows); shows its key once
#   install-ultron-server.sh unpair NAME      that device's key stops working at once
#   install-ultron-server.sh status    is it running, which devices are paired
#   install-ultron-server.sh remove    stop and remove the service (keeps data and user)
#
# Settings (environment): ULTRON_REPO, ULTRON_REF, ULTRON_PORT (default 8000).
# Needs beforehand: git, curl, Ollama running with one model, and Tailscale.
# No secret is ever passed on the command line: AI keys go in the keys file.
set -euo pipefail

REPO="${ULTRON_REPO:-https://github.com/codeWithNitish01/OpenUltron}"
REF="${ULTRON_REF:-main}"
PORT="${ULTRON_PORT:-8000}"
RUN_AS=ultron
HOME_DIR=/var/lib/ultron
SRC="$HOME_DIR/OpenUltron"
CONF="$HOME_DIR/.openjarvis"
KEYS="$CONF/cloud-keys.env"
UNIT=/etc/systemd/system/ultron.service
OLLAMA_URL="${OLLAMA_HOST:-http://127.0.0.1:11434}"

die() { echo "error: $*" >&2; exit 1; }
as_ultron() { runuser -u "$RUN_AS" -- env HOME="$HOME_DIR" "$@"; }

if ! [[ "$PORT" =~ ^[0-9]{4,5}$ ]] || ((PORT < 1024 || PORT > 65535)); then
  die "ULTRON_PORT must be 1024-65535"
fi
[[ "$OLLAMA_URL" =~ ^https?://[A-Za-z0-9.:_-]+$ ]] || die "OLLAMA_HOST must be http(s)://host:port"
[[ "$REPO" =~ ^https://[A-Za-z0-9./_-]+$ ]] || die "ULTRON_REPO must be an https:// URL"
[[ "$REF" =~ ^[A-Za-z0-9._/-]+$ ]] || die "ULTRON_REF has characters a branch name cannot have"
[[ $EUID -eq 0 ]] || die "run as root"

install() {
  for tool in git curl systemctl runuser; do
    command -v "$tool" >/dev/null || die "$tool is not installed"
  done
  local models
  models=$(curl -fsS -m 5 "$OLLAMA_URL/api/tags" || true)
  [[ "$models" == *'"name"'* ]] ||
    die "Ollama is not answering at $OLLAMA_URL with a model. Ultron needs one to start: install Ollama, then 'ollama pull qwen3.5:2b'"

  if ! id "$RUN_AS" >/dev/null 2>&1; then
    useradd --system --create-home --home-dir "$HOME_DIR" --shell /usr/sbin/nologin "$RUN_AS"
  fi
  if [[ " $(id -nG "$RUN_AS") " =~ \ (docker|sudo|wheel|adm)\  ]]; then
    die "user $RUN_AS is in a privileged group (docker/sudo); remove it first"
  fi
  chmod 750 "$HOME_DIR"

  if [[ ! -x "$HOME_DIR/.local/bin/uv" ]]; then
    as_ultron sh -c 'curl -LsSf https://astral.sh/uv/install.sh | env UV_NO_MODIFY_PATH=1 sh'
    [[ -x "$HOME_DIR/.local/bin/uv" ]] || die "uv could not be installed (is astral.sh reachable?)"
  fi
  if [[ -d "$SRC/.git" ]]; then
    as_ultron git -C "$SRC" remote set-url origin "$REPO"
    as_ultron git -C "$SRC" fetch --depth 1 origin "$REF"
    as_ultron git -C "$SRC" checkout -q FETCH_HEAD
  else
    as_ultron git clone --depth 1 --branch "$REF" "$REPO" "$SRC"
  fi
  # Without server mode any local user or container would have full access.
  { grep -q '^def server_mode' "$SRC/src/ultron/phone_link.py" && [[ -f "$SRC/src/ultron/devices.py" ]]; } ||
    die "$REPO ($REF) has no server mode with device keys; set ULTRON_REPO and ULTRON_REF to a version that does"
  (cd "$SRC" && as_ultron "$HOME_DIR/.local/bin/uv" sync --locked --python 3.11 \
    --extra desktop --extra ultron-desktop)

  as_ultron mkdir -p "$CONF"
  chmod 700 "$CONF"
  if [[ ! -e "$KEYS" ]]; then
    as_ultron sh -c "umask 077; printf '%s\n' \
      '# AI keys and settings for Ultron. One NAME=value per line. Never commit this file.' \
      '# NVIDIA_API_KEY=' '# OPENROUTER_API_KEY=' > '$KEYS'"
  fi
  chmod 600 "$KEYS"

  cat > "$UNIT" <<UNIT_EOF
[Unit]
Description=Ultron server (voice assistant brain)
After=network-online.target ollama.service
Wants=network-online.target

[Service]
User=$RUN_AS
WorkingDirectory=$SRC
Environment=HOME=$HOME_DIR
Environment=OLLAMA_HOST=$OLLAMA_URL
Environment=ULTRON_SERVER_MODE=1
Environment=ULTRON_DISABLE_AUTO_SEARCH=1
Environment=ULTRON_DISABLE_CLOUD_VOICE=1
Environment=ULTRON_DISABLE_BUGBOUNTY=1
Environment=OPENJARVIS_NO_UPDATE_CHECK=1
ExecStart=$SRC/.venv/bin/python -m ultron.cli serve --host 127.0.0.1 --port $PORT
Restart=on-failure
RestartSec=5
UMask=0077
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ReadWritePaths=$HOME_DIR
ProtectHome=true
ProtectControlGroups=true
ProtectKernelLogs=true
ProtectKernelModules=true
ProtectKernelTunables=true
RestrictRealtime=true
RestrictSUIDSGID=true
LockPersonality=true

[Install]
WantedBy=multi-user.target
UNIT_EOF
  systemctl daemon-reload
  systemctl enable ultron.service
  systemctl restart ultron.service # not "enable --now": an update must replace the running version

  for _ in $(seq 1 60); do
    curl -fsS -m 2 "http://127.0.0.1:$PORT/health" >/dev/null 2>&1 && break
    sleep 2
  done
  curl -fsS -m 2 "http://127.0.0.1:$PORT/health" >/dev/null ||
    die "the server did not come up: journalctl -u ultron -n 50"
  echo "Ultron is running on 127.0.0.1:$PORT."
  echo "Next: 1) put an AI key in $KEYS and 'systemctl restart ultron'"
  echo "      2) tailscale serve --bg $PORT"
  echo "      3) $0 pair my-phone android   (and: pair my-mac mac)"
}

link() { (cd "$SRC" && as_ultron "$SRC/.venv/bin/python" -m ultron.devices "$@"); }

pair() {
  local key name=""
  [[ -x "$SRC/.venv/bin/python" ]] || die "Ultron is not installed: run '$0 install' first"
  [[ -n "${1:-}" && -n "${2:-}" ]] || die "usage: $0 pair NAME mac|android|linux|windows"
  key=$(link add --kind "$2" -- "$1") || die "$key"
  echo "Device key for $1, shown only now: $key"
  echo "Phone: type it in the app, Settings > Your PC."
  echo "Computer: python -m ultron.server_link set ADDRESS   (it asks for the key)"
  if command -v tailscale >/dev/null; then
    name=$(tailscale status --json 2>/dev/null | "$SRC/.venv/bin/python" -I -c \
      'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null) || name=""
  fi
  if [[ -n "$name" ]]; then
    echo "Address: https://$name"
  else
    echo "No Tailscale address: install Tailscale, 'tailscale up', then 'tailscale serve --bg $PORT'."
  fi
  echo "Whoever has this key and access to your tailnet can use Ultron. To lock this device out: $0 unpair '$1'"
}

unpair() {
  [[ -n "${1:-}" ]] || die "usage: $0 unpair NAME"
  link remove -- "$1"
}

status() {
  systemctl is-active ultron.service || true
  curl -fsS -m 5 "http://127.0.0.1:$PORT/health" || echo "not answering on port $PORT"
  echo
  echo "Paired devices:"
  link list
}

remove() {
  systemctl disable --now ultron.service 2>/dev/null || true
  rm -f "$UNIT"
  systemctl daemon-reload
  echo "Service removed. Data is kept in $HOME_DIR (delete it and the user by hand if wanted)."
}

case "${1:-}" in
  install | pair | unpair | status | remove)
    cmd=$1
    shift
    "$cmd" "$@"
    ;;
  *) sed -n '2,/^set /{/^#/s/^# \{0,1\}//p}' "$0"; exit 2 ;;
esac
