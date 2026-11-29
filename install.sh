#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ ! -f .env ]; then
  umask 077
  printf 'EMS_BIND_IP=127.0.0.1\nEMS_WEB_PORT=8096\nEMS_UDP_PORT=51820\nEMS_PUBLIC_URL=http://localhost:8096\n' > .env
fi
docker compose up -d --build
docker compose ps
printf '\nLocal panel: http://localhost:8096/admin\nAdmin username: admin. Temporary first-login password: EMSebi-Setup-2026. Change it in the web panel.\n'
