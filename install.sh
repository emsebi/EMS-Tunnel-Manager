#!/bin/bash
set -Eeuo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
mode="${1:-install}"
case "$mode" in install|port|update) ;; *) echo "Usage: bash install.sh [install|port|update]" >&2; exit 2;; esac
as_root(){ if [[ $(id -u) == 0 ]]; then "$@"; else command -v sudo >/dev/null || { echo 'Run as root or install sudo.' >&2; exit 1; }; sudo "$@"; fi; }
ensure_docker(){
  if ! command -v docker >/dev/null || ! docker compose version >/dev/null 2>&1 || ! command -v git >/dev/null; then
    command -v apt-get >/dev/null || { echo 'Automatic prerequisite installation supports Debian/Ubuntu; install Git, Docker and Compose v2 first.' >&2; exit 1; }
    as_root apt-get update
    if ! command -v git >/dev/null; then as_root apt-get install -y git; fi
    if ! command -v docker >/dev/null; then as_root apt-get install -y docker.io; fi
    if ! docker compose version >/dev/null 2>&1; then
      for package in docker-compose-v2 docker-compose-plugin docker-compose; do
        if apt-cache show "$package" 2>/dev/null | grep -Eq '^Version: (2:)?2\.'; then
          as_root apt-get install -y "$package"
          break
        fi
      done
    fi
  fi
  docker compose version >/dev/null 2>&1 || { echo 'Compose v2 is required. Install it from the official Docker instructions and rerun.' >&2; exit 1; }
  if ! docker info >/dev/null 2>&1 && command -v systemctl >/dev/null; then as_root systemctl enable --now docker || true; fi
  docker info >/dev/null 2>&1 || { echo 'Docker unavailable; run with sudo or use an authorized Docker account.' >&2; exit 1; }
}
ensure_docker
if docker container inspect ems-tunnel-manager >/dev/null 2>&1; then
  actual_dir="$(docker inspect --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' ems-tunnel-manager)"
  actual_project="$(docker inspect --format '{{index .Config.Labels "com.docker.compose.project"}}' ems-tunnel-manager)"
  [[ -n "$actual_project" && "$actual_dir" == "$PWD" ]] || { echo 'Existing container belongs to a different checkout/project. Use its original install directory.' >&2; exit 1; }
  export COMPOSE_PROJECT_NAME="$actual_project"
fi
if [[ "$mode" == update ]]; then bash update.sh; exit; fi
[[ -t 0 ]] || { echo 'Interactive terminal required.'; exit 1; }
if [[ "$mode" == port && ! -f .env ]]; then echo 'Install or create .env first.'; exit 1; fi
getenv(){ [[ ! -f .env ]] || sed -n "s/^$1=//p" .env | tail -1; }
current="$(getenv EMS_WEB_PORT)"
current="${current:-8096}"
published="$(docker compose port ems-tunnel 8080 2>/dev/null | head -1 || true)"
published="${published##*:}"
port_busy(){
  local p="$1"
  if command -v ss >/dev/null && ss -H -ltn | awk -v p=":$p" '$4 ~ p"$" {f=1} END{exit !f}'; then return 0; fi
  docker ps --format '{{.Ports}}' | grep -Eq ":$p->"
}
while true; do
  read -r -p "Panel port [$current]: " port
  port="${port:-$current}"
  if [[ ! "$port" =~ ^[0-9]{1,5}$ ]] || ((10#$port < 1 || 10#$port > 65535)); then echo 'Invalid port'; continue; fi
  port="$((10#$port))"
  if [[ "$port" != "$published" ]] && port_busy "$port"; then echo 'Port already in use; choose another.'; continue; fi
  break
done
bind="$(getenv EMS_BIND_IP)"; bind="${bind:-0.0.0.0}"
udp="$(getenv EMS_UDP_PORT)"; udp="${udp:-51820}"
url="$(getenv EMS_PUBLIC_URL)"
default_url="${url:-http://localhost:$port}"
if [[ "$port" != "$current" && "$default_url" =~ ^http://[^/]+:$current/?$ ]]; then default_url="${default_url%/}"; default_url="${default_url%:$current}:$port"; fi
read -r -p "Public panel URL [$default_url]: " url
url="${url:-$default_url}"
[[ "$url" =~ ^https?://[a-zA-Z0-9.:-]+/?$ ]] || { echo 'Use a valid HTTP(S) URL with hostname and optional port.'; exit 1; }
tmp="$(mktemp .env-port.XXXXXX)"
backup="$(mktemp .env-backup.XXXXXX)"
had=0
if [[ -f .env ]]; then
  cp .env "$backup"; had=1
  awk '!/^(EMS_WEB_PORT|EMS_PUBLIC_URL|EMS_BIND_IP|EMS_UDP_PORT)=/' .env >"$tmp"
fi
printf 'EMS_BIND_IP=%s\nEMS_WEB_PORT=%s\nEMS_UDP_PORT=%s\nEMS_PUBLIC_URL=%s\n' "$bind" "$port" "$udp" "$url" >>"$tmp"
mv "$tmp" .env
rollback(){ if ((had)); then mv "$backup" .env; else rm -f .env "$backup"; fi; }
if [[ "$mode" == install ]]; then
  if ! docker compose build ems-tunnel; then rollback; exit 1; fi
  # The one-shot container shares data but publishes no ports.
  if ! docker compose run --rm --no-deps ems-tunnel sh -c 'if [ ! -f /data/admin-password.hash ]; then python3 /app/webapp.py reset-password; else echo "Existing administrator preserved."; fi'; then rollback; exit 1; fi
fi
if ! docker compose up -d --no-deps --no-build ems-tunnel; then
  rollback
  if ((had)); then docker compose up -d --no-deps --no-build ems-tunnel || true; fi
  echo 'Port change failed; restored previous configuration.' >&2
  exit 1
fi
rm -f "$backup"
docker compose ps
echo "Panel: $url/admin"
echo 'Use the administrator username and password configured during installation.'
echo 'Change port: bash install.sh port'
echo 'Reset password: docker exec -it ems-tunnel-manager python3 /app/webapp.py reset-password'
