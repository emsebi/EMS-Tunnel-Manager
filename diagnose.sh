#!/bin/sh
# Run from the Linux VM; read-only diagnostics, no passwords printed.
set -eu
echo '=== Docker container ==='
docker ps -a --filter name=ems-tunnel-manager --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
echo '=== Listener ==='
docker port ems-tunnel-manager 8080/tcp 2>/dev/null || true
echo '=== State ==='
docker exec ems-tunnel-manager python3 /app/webapp.py status 2>&1 || true
echo '=== Health ==='
curl --max-time 3 -sS http://127.0.0.1:8096/healthz || true
echo
echo '=== Recent logs (may contain one-time setup code: keep private) ==='
docker logs --tail 30 ems-tunnel-manager 2>&1 || true
echo '=== VM IPs ==='
hostname -I 2>/dev/null || true
echo '=== Quick recovery ==='
echo 'New installation code: docker exec ems-tunnel-manager cat /data/setup-code'
echo 'Reset password: docker exec -it ems-tunnel-manager python3 /app/webapp.py reset-password'
echo 'Update Linux Docker: cd EMS-Tunnel-Manager && sh update.sh'
