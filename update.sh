#!/bin/sh
# Update only EMS Tunnel Manager Linux Docker deployment, preserving /data.
set -eu
cd "$(dirname "$0")"
git_safe() { git -c "safe.directory=$PWD" "$@"; }
command -v git >/dev/null
command -v docker >/dev/null
origin="$(git_safe remote get-url origin)"
case "$origin" in
  https://github.com/emsebi/EMS-Tunnel-Manager|https://github.com/emsebi/EMS-Tunnel-Manager.git|git@github.com:emsebi/EMS-Tunnel-Manager.git) ;;
  *) echo "Unexpected Git origin: refusing to upgrade the wrong project" >&2; exit 1 ;;
esac
[ -z "$(git_safe status --porcelain --untracked-files=no)" ] || {
  echo "Source tree has local tracked modifications; refusing to overwrite." >&2
  exit 1
}
old="$(git_safe rev-parse HEAD)"
git_safe pull --ff-only
if ! docker compose build ems-tunnel; then
  echo "Build failed, restoring previous revision; live container unchanged." >&2
  git_safe reset --hard "$old"
  exit 1
fi
docker compose up -d --no-deps ems-tunnel
docker ps --filter name='^/ems-tunnel-manager$'
docker exec ems-tunnel-manager python3 /app/webapp.py status
echo "Data volume and admin password preserved. This command is for Linux Docker only."
