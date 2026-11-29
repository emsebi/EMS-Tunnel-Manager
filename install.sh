#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ ! -f .env ]; then
  umask 077
  printf 'EMS_ADMIN_PASSWORD=%s\nEMS_BIND_IP=127.0.0.1\nEMS_WEB_PORT=8096\nEMS_UDP_PORT=51820\nEMS_PUBLIC_URL=http://localhost:8096\n' "$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')" > .env
fi
docker compose up -d --build
docker compose ps
printf '\nLocal panel: http://localhost:8096/admin\nAdmin username: admin. Password stored in .env (keep private).\n'
