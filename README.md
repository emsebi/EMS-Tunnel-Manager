# EMSebi · EMS Tunnel Manager

**English** | [فارسی — راهنمای نصب](README_FA.md)

## Screenshots

Actual browser captures from a clean, isolated running container; no real router or user records are included.

**User panel**

![User panel](docs/screenshots/user.png)

**Administrator panel**

![Admin panel](docs/screenshots/admin.png)


Independent network tunnel gateway for Linux / Docker, with optional MikroTik integration.

**Status: 0.2.0 lab candidate — single-peer WireGuard web panel and original CLI; not production-certified.**

## Docker web panel

See [installation, access and image export](docs/WEB_PANEL.md). Run `sh install.sh` on a Linux Docker host. The user page shows connection status; `/admin` configures a single peer and provides the access QR. The Docker workflow builds an importable image archive after HTTP smoke tests. Real peer and MikroTik compatibility tests remain required.

## Quick start — web panel

```bash
git clone https://github.com/emsebi/EMS-Tunnel-Manager.git
cd EMS-Tunnel-Manager
sh install.sh
```

Default web port: 8096 (loopback only until configured). Use `/` for status and `/admin` for settings. Administrator username: `admin`. New installs have no preset password: `/admin` shows a first-run setup form. Get the one-time setup code via `docker exec ems-tunnel-manager cat /data/setup-code`, then set your own password. Reset later with `docker exec -it ems-tunnel-manager python3 /app/webapp.py reset-password`. Configure the LAN bind address and public URL, set up trusted HTTPS for PWA installation, and share the generated QR code.

## Architecture

- Standalone Docker WireGuard node on **each Linux endpoint**.
- MikroTik can forward selected LAN traffic to the Linux gateway using routes that the network administrator explicitly configures.
- Route Manager / Address List management is a separate project. No shared database or runtime requirements.
- The gateway implementation never automatically changes RouterOS NAT, firewall, mangle, or routing.

## Quick start — CLI alternative

Install Docker Engine + Compose, `python3`, and `wireguard-tools` (`wg`) on two Linux hosts.
Open your chosen WireGuard **UDP** port between them.

On each host, generate a separate node identity:

```bash
python3 tunnelctl.py init --dir ~/ems-tunnel
```

Exchange **only** each host's printed public key.

On **host A**:

```bash
python3 tunnelctl.py render --dir ~/ems-tunnel --local-ip 10.222.0.1/30 --remote-ip 10.222.0.2 --remote-key B_PUBLIC_KEY --endpoint B_PUBLIC_IP --allowed 10.222.0.2/32,192.168.20.0/24
cd ~/ems-tunnel && docker compose up -d
```

On **host B**:

```bash
python3 tunnelctl.py render --dir ~/ems-tunnel --local-ip 10.222.0.2/30 --remote-ip 10.222.0.1 --remote-key A_PUBLIC_KEY --endpoint A_PUBLIC_IP --allowed 10.222.0.1/32,192.168.10.0/24
cd ~/ems-tunnel && docker compose up -d
```

Review `docker exec ems-tunnel-tunnel1 wg show`, forward rules and reciprocal routes before sending LAN traffic. The generated `wg0.conf` uses `Table = off`; it does **not** create routes for remote LANs automatically.

See [deployment and routing guide](docs/TUNNEL_GATEWAY.md).

## Roadmap

1. Pairing wizard, authenticated remote agent, real UDP handshake health check and bandwidth benchmarking.
2. Multi-tunnel policies, failover and performance diagnostics.
3. RouterOS v7 native tunnel configuration generation, RouterOS container compatibility validation.
4. Optional Backhaul / BackPack transports, then GRE/EoIP/VXLAN Layer 2 overlays as supported.

**Avoid installing unreviewed tunnel scripts on production routers or live networks.** Prototype needs end-to-end Linux and RouterOS device testing before a stable release.

## Support & Donate

- Iranian rial: [Reymit](https://reymit.ir/EMSebi)
- Contact: [@EMSebi on Telegram](https://t.me/EMSebi)


## First login / نخستین ورود

New installs: open `http://VM_LAN_IP:8096/admin`; enter the one-time code printed by `docker exec ems-tunnel-manager cat /data/setup-code`, then choose an admin password. Existing installations: use `docker exec -it ems-tunnel-manager python3 /app/webapp.py reset-password` if the password is unknown. On Linux Docker hosts, `sh update.sh` upgrades without removing the persistent volume. **Web update button checks only; it does not install updates.** See [Access and recovery](docs/ACCESS_RECOVERY.md).
