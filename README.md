> **Deployment targets (2026-12-04):** Linux Docker and MikroTik RouterOS Container are separate build targets. [Roles, installation differences, limitations and acceptance](docs/DEPLOYMENT_TARGETS_AND_ROLES.md). Current images are **UI/configuration candidates**, not bundled Xray/sing-box/Paqet execution engines; do not claim actual traffic works without network tests.

# EMSebi · EMS Tunnel Manager

**English** | [فارسی — راهنمای نصب](README_FA.md)

## Screenshots

Actual browser captures from a clean, isolated running container; no real router or user records are included.

**User panel**

![User panel](docs/screenshots/user.png)

**Administrator panel**

![Admin panel](docs/screenshots/admin.png)


Independent network tunnel gateway for Linux / Docker, with optional MikroTik integration.

**Status: experimental multi-WireGuard + RouterOS SNAT L3 gateway prototype; not production-certified or validated on RouterOS Container.**

## Docker web panel

See [installation, access and image export](docs/WEB_PANEL.md). Run `bash install.sh` on a Linux Docker host. The user page shows connection status; `/admin` configures a single peer and provides the access QR. The Docker workflow builds an importable image archive after HTTP smoke tests. Real peer and MikroTik compatibility tests remain required.

## Quick start — web panel

```bash
git clone https://github.com/emsebi/EMS-Tunnel-Manager.git
cd EMS-Tunnel-Manager
bash install.sh
```

Default web port: 8096. The interactive Bash installer asks for a free port, public URL and administrator username/password on a new installation. Run `bash install.sh port` to change the published web port without deleting persistent data. Change administrator credentials in the password settings page or use `docker exec -it ems-tunnel-manager python3 /app/webapp.py reset-password`. Manual Docker installs retain one-time setup-code authentication. Restrict panel access and use trusted HTTPS.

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

## First login / نخستین ورود

For a manual Docker installation, open `/admin` and use the one-time setup code. With the interactive installer, log in using the administrator credentials entered during setup. Update from the original directory using `bash install.sh update`; the web update button checks only.


## RouterOS-controlled multi-path L3 lab

A single container now has a preliminary SNAT source-identity → independent Linux policy route → WireGuard tunnel dataplane. The destination setup scripts install a WG peer, forwarding and source NAT. The Admin multi-tunnel page supplies a **review-only RouterOS policy template**. No users are added in Docker. **This is not yet a demonstrated working RouterOS↔Container deployment**, and does not implement VLESS/VMess/BackPack gateway protocols. See [the precise constraints and lab acceptance steps](docs/MULTIPATH_WG_L3_LAB.md).

---

### سازنده و حمایت مالی | Author & Support

**Ebrahim Mamani / ابراهیم مامانی (EMSebi)** · [GitHub](https://github.com/emsebi) · [Telegram](https://t.me/EMSebi) · [★ Star](https://github.com/emsebi/EMS-Tunnel-Manager) · [Donate / حمایت مالی](https://reymit.ir/EMSebi)

<details>
<summary>Crypto donations / حمایت با ارز دیجیتال</summary>

- BTC: `bc1qy5ktdduz7p23nds67u4tmpa3se4cetxsnurzr0`
- USDT (TRC20): `TTtgCYCdWR8PxdacyWgaRPX6cj4raD2BxH`

</details>
