# Working design: RouterOS selects paths, ONE EMS container transports traffic

**Stage:** lab dataplane candidate, not yet tested on user's RouterOS/CHR. No users are managed in EMS.

## Network
- RouterOS owns all address lists, GRE/OVPN paths, route tables and policy script.
- Single EMS RouterOS Container/VETH: bridge `br-ems`, router `10.250.0.1/24`, container `10.250.0.2/24`, default gateway for container `10.250.0.1`.
- First WG: MikroTik SNAT source identity `10.250.0.10` -> container's `ip rule from 10.250.0.10 table 101` -> `wg1`.
- Second WG: `10.250.0.20` -> table 102 -> `wg2`.
- Only one shared container UI and one VETH; no per-user configuration in container.
- Container WireGuard peer `AllowedIPs = 0.0.0.0/0` combined with `Table = off`; source-specific IP policy rules decide path. Normal underlay endpoint connections use the main table.
- Each destination's WG Peer permits its SNAT identity and its local WG tunnel IP. Destination server routes return packets and SNATs only its identity onto WAN; requires IPv4 forwarding and iptables (generated destination setup script configures these).
- Linux policy tables always have an `unreachable default metric 427` fallback; the up tunnel has lower metric `10`. If wg interface disappears, user traffic fails closed rather than using default WAN.

## What to do in the web admin
1. Add named tunnel with remote server IP or DNS + remote WireGuard UDP port, local and remote WG IP.
2. Download **Server setup script** (contains private key) and run on your authorized destination Ubuntu/Debian server as root after review. Keep it secret.
3. Allow destination UDP port in WAN firewall.
4. Click Start. Confirm recent handshake, Ping and optional iperf3 (requires manually started server `iperf3 -s` on remote endpoint).
5. Download RouterOS template. Review existing FastTrack, mangle, NAT, other GRE/OVPN route priorities, and LAN bypass before applying in Safe Mode. Populate the generated RouterOS source address lists yourself with your regular scripts.
6. Verify container `ip -4 rule show` and `ip -4 route show table 101`; ensure `unreachable` remains if tunnel stops.
7. Only then route one authorized lab client through it; compare observed external IP versus destination-server WAN and confirm return NAT.

## Why this may not work on Linux VM's existing Docker bridge unchanged

The existing Linux VM Docker Compose network is **not the RouterOS VETH subnet**. Sending RouterOS traffic to `10.250.0.2` requires a reachable L3 interface at that address, or a separately configured routed Docker host gateway/macvlan. A published web port (8096) does not make Docker itself an IP gateway. **Do not paste RouterOS VETH template directly onto the user's production MikroTik to target Linux Docker bridge.** This must be tested separately on CHR container, or with an explicitly verified routed Linux network.

## Constraints / open
- Requires kernel WireGuard, NET_ADMIN, IP forwarding, iproute2 and routing-rule support. RouterOS Container kernel permissions and architecture still need real verification.
- VLESS/VMess/Trojan/BackPack currently do **not** participate in this L3 dataplane. SOCKSify+sing-box can be a separate TCP-only initial integration and must not be misrepresented as UDP/full-IP.
- IPv6 not included. Marking, FastTrack exclusions, load-balancing and failover must be tested with actual RouterOS.
- No changes to any other RouterOS tunnel or customer profile are made automatically.
