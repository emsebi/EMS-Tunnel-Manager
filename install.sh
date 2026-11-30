#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ ! -f .env ]; then
  umask 077
  printf 'EMS_BIND_IP=0.0.0.0\nEMS_WEB_PORT=8096\nEMS_UDP_PORT=51820\nEMS_PUBLIC_URL=http://localhost:8096\n' > .env
fi
docker compose up -d --build
docker compose ps
echo
echo 'EMS Tunnel Manager first-time setup (no default password).'
echo 'Use http://VM_LAN_IP:8096/admin and select your own password.'
echo 'Find the one-time setup code with:'
echo '  docker exec ems-tunnel-manager cat /data/setup-code'
echo 'Or reset the password later with:'
echo '  docker exec -it ems-tunnel-manager python3 /app/webapp.py reset-password'
echo 'To update Linux Docker version from this directory: sh update.sh'
echo 'Note: port 8096 is exposed to LAN; restrict firewall / use HTTPS before untrusted access.'
