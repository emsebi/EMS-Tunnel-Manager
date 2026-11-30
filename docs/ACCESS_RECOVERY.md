# Access and recovery (Lab)

## First deployment
From the Linux Docker host, in the repository directory, run:

```sh
sh install.sh
docker ps --filter name=ems-tunnel-manager
docker logs --tail 40 ems-tunnel-manager
```

Open `http://VM_LAN_IP:8096/admin` on your own trusted LAN. New installs have **no default password** and show the *First-time admin setup* form. Get a one-time setup code from the container:

```sh
docker exec ems-tunnel-manager cat /data/setup-code
```

Enter it in the form, choose your own new password and confirm it. Thereafter sign in with username `admin` and the password you chose.

If the installation already existed, the stored password is preserved. If you do not know it, reset it without knowing the old password:

```sh
docker exec -it ems-tunnel-manager python3 /app/webapp.py reset-password
```

The admin password is retained in the persistent `/data` Docker volume. Do not remove that volume on upgrades. A browser may cache the old HTTP Basic credentials: close its tab or use a private window after reset.

## Diagnose

```sh
docker compose ps
docker logs --tail 80 ems-tunnel-manager
docker exec ems-tunnel-manager python3 /app/webapp.py status
curl -I http://127.0.0.1:8096/healthz
```

The lab installer publishes port 8096 to `0.0.0.0` to allow LAN testing. Restrict it in the VM firewall, and enable trusted HTTPS before accessing the admin panel across an untrusted network. If using a public VM, use loopback binding and a trusted reverse proxy instead.

## Update

On **Linux Docker host**, inside the checked-out repository, run `sh update.sh`. This builds updated source first then recreates the container while preserving its named data volume. Do not remove volumes.

The web UI's **Check updates** control is read-only. RouterOS Container in-place application update is not implemented; RouterOS images require staged replacement and tested rollback. Do not use Linux Docker Compose commands inside RouterOS.

This remains a single-peer WireGuard lab build, **not** a completed multi-tunnel production router.
