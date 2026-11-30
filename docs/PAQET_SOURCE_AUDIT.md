# Paqet evaluation and NAT-aware tunnel UX (2026-12-01)

## Verified sources (not copied into EMS)

- Reference **behzadea12/Paqet-Panel**: https://github.com/behzadea12/Paqet-Panel — release v0.7.44 (2026-11-17); provides English/Persian web UI, start/stop, paired client/server, nodes, traffic graphs, tests and alerts according to README. Repository root contains installer/readme/assets, but not a Dockerfile or the sources to the distributed panel binary. Installation expects Linux **systemd**, root, libpcap and host networking.
- Its \`LICENSE\` says **proprietary**, explicitly permitting download/run but not redistribution, modification or published derivative works without permission. We must **not copy** panel source, styles, assets or distribute its binary in EMS. Links may be cited as external references only.
- Reference **hanselime/paqet**: https://github.com/hanselime/paqet — original raw packet KCP/smux proxy **MIT licensed**. Read \`README.md\`, \`example/client.yaml.example\` and \`example/server.yaml.example\`. Client role opens a local SOCKS5 listener, and connects to \`server.addr\` using raw TCP frames and KCP; it needs the local NIC, IPv4 address, gateway MAC and a matching KCP key. The remote server needs an accessible listen IP and port with appropriate kernel firewall NOTRACK/RST controls. A nonstandard high port like 9999 is recommended; the official README discourages 80/443 for Paqet raw transport because of potential iptables conflicts.
- Paqet is **not a generic NAT traversal guarantee**. The client can initiate outward from behind many home NATs with no home inbound port-forward, but carrier-grade NAT, restrictive mappings, DPI, ISP behavior and PCAP permissions may prevent stable bidirectional traffic. The server normally must be reachable on public IP/hostname and the configured port; server-side NAT may require port forwarding. Verify in real lab instead of asserting universal compatibility.
- Docker/RouterOS 7 container: **unverified**. Raw socket, libpcap, gateway MAC, VETH, NAT/return, CAP_NET_RAW/NET_ADMIN and actual physical/virtual interface access may differ between regular Docker and MikroTik containers. Exposing TCP 8096 for GUI does not expose a raw transport.

## EMS implementation (UI-first only)

- \`/admin/paqet\` implements Paqet client profile CRUD, remote IP/DNS + port, local SOCKS5 listener port, KCP key/mode/connections, optional foreign server config/reference and read-only detection of client NIC/IP/gateway MAC.
- Saving a Paqet client automatically creates one **managed SOCKS5 outbound** in the regular EMS profile list: \`engine=paqet\`, \`protocol=socks\`, \`127.0.0.1:local_socks_port\`. This is selectable by the existing WireGuard **inbound** editor. Deletion unassigns its connected WG inbounds but does not delete the inbound definitions.
- Download \`client.yaml\` ONLY if the local NIC, IP and gateway MAC are filled in. YAML holds the KCP secret; admin authentication required. The source server YAML/reference stays admin-only.
- This is a draft and **not a functioning Paqet tunnel**: the engine is not in the Docker image, processes are not launched, and no raw-IP tables, firewall, NAT or actual forwarding are applied. A real SOCKS connection cannot exist until future engine integration.
- Future milestone: build or acquire an appropriately licensed version-pinned MIT paqet core per CPU architecture, validate binary checksums/signatures where possible; lifecycle manager, automatic network interface validation, remote config generator, health probes (live Paqet ping + SOCKS5 IP), Docker and RouterOS access acceptance, failsafe rollback. Implement independently with our own code and UI.

## Future requirements labels by transport

| Transport | Client behind home NAT | What must be reachable externally |
| --- | --- | --- |
| Paqet raw-TCP client | Usually possible without home port-forward, but **not guaranteed** | Paqet server public/reachable IP and raw TCP port, server firewall adjustments |
| VLESS / VMess / Reality client | Supported by ordinary outbound TCP/UDP NAT in typical settings | Remote Xray/sing-box listener port, often 443 but configurable |
| Backhaul / reverse TCP client | Typically possible when home side dials outward | Server/relay publicly reachable listener, user-chosen port e.g. 2022 |
| WireGuard client | Typical home NAT outgoing UDP | Remote server UDP endpoint; if server is behind NAT, forward its UDP port |
| GRE / IPIP | Not automatically compatible with NAT | Protocol 47 / protocol 4 connectivity and routable IP or compatible NAT, **not** TCP 443/2022 |
| VXLAN | Depends on UDP routing/NAT | UDP port (often 4789) and bidirectional reachability |
| OpenVPN server behind NAT | Inbound port-forward or routable address needed | Chosen UDP/TCP server listen port |

Port 443 and 2022 are **examples**, never mandatory for every tunnel type. UI should show exact selected port and whether it is TCP, UDP or an IP protocol. Do not mix multiplexing (TCP Mux), split tunnel, and network tunnel types.

## Acceptance
1. Saved Paqet draft generates/selects a SOCKS outbound in the web admin without CLI.
2. Existing WG inbound can choose a Paqet-managed outbound, and several WG inbounds can share one.
3. No fake running status/traffic numbers.
4. Save, edit, delete, export, and secret masking have unit and HTTP tests.
5. The final live deployment (Docker and RouterOS) must be verified separately; never claim it works behind NAT without actual packet/egress tests.
