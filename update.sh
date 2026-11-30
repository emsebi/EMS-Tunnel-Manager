#!/bin/sh
# Safe-ish Linux Docker host updater: preserve /data Docker volume and use a build-first flow.
set -eu
cd "$(dirname "$0")"
if ! command -v git >/dev/null || ! command -v docker >/dev/null; then
  echo "git and Docker Compose are required on the Linux host." >&2
  exit 1
fi
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "Local changes found; aborting rather than overwriting your configuration." >&2
  exit 1
fi
PREVIOUS="$(git rev-parse HEAD)"
git pull --ff-only
if ! docker compose build; then
  echo "Build failed. Restoring source revision $PREVIOUS. Running container unchanged." >&2
  git reset --hard "$PREVIOUS"
  exit 1
fi
docker compose up -d --no-deps
echo "Updated containers; persistent data volume and admin password were retained."
echo "Check health: docker exec ems-tunnel-manager python3 /app/webapp.py status"
echo "On RouterOS Container, this script is not supported: image replacement must be staged and validated separately."
