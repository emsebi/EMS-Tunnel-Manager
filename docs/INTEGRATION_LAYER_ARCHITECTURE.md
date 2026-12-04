# The integration-layer product (operator-verified 3x-ui baseline)

## Key correction
EMS Tunnel Manager should NOT rebuild a smaller x-ui from scratch. The existing 3x-ui Sanaei Docker install already does the user's required inbound accounts, inbound WireGuard, outbound configs and routing. The missing product is an **integration and orchestration layer** that creates a communication transport to a destination and automatically plugs that transport into a selected Xray outbound, while retaining valid client/server configurations.

## User's tested puzzle
1. Start a Linux or RouterOS container with 3x-ui/Xray inbound and outbound.
2. Define client/WireGuard inbounds, assign router or user traffic.
3. Choose foreign endpoint (e.g. German Xray VLESS/Reality configuration).
4. Foreign public server IP may be filtered/unreachable directly from user's ISP.
5. First create a *separate* reachability mechanism via Paqet (raw TCP/KCP SOCKS), Backhaul/reverse/forward or GRE/OVPN (as supported by location and NAT).
6. Choose whether the transport yields (a) **remote tunnel IP** such as 10.11.10.1, (b) **localhost TCP forward** like 127.0.0.1:15443, or (c) **local SOCKS5 proxy** like 127.0.0.1:1080.
7. Only then create/connect the foreign Xray outbound *through that transport*. Never assume all transports produce a tunnel IP.
8. Route a selected Xray inboundTag, e.g. client VLESS or MikroTik WireGuard inbound, to the created Xray outboundTag.
9. Observe from UI: transport health, outbound connectivity, actual IP from server, bytes and failure/recovery. **Never invent live metrics.**

## Mechanism by transport output
- **TUN/IP tunnel:** preserve remote server endpoint identity and ensure route for Xray target through tunnel interface; using 10.11.10.1 works only when server endpoint actually listens/routs at that address. Prevent DNS and NAT leaks and ensure correct return routing.
- **TCP forward:** an explicit local listener (example localhost:15443) maps to remote service listening on remote IP:443. Outbound config must retain protocol/Reality SNI/serverName/Host/fingerprint and certificate verification as required; substituting localhost hostname without retaining original remote TLS identity breaks some configs.
- **SOCKS5:** a local Paqet SOCKS can become an intermediate Xray SOCKS outbound. In current Xray, outbound streamSettings.sockopt.dialerProxy can select the intermediate outbound when compatible; proxySettings was removed in recent Xray revisions. Verify core version and TCP/UDP support. Paqet client itself does not promise routed raw IP or universal UDP connectivity.
- **Native MikroTik GRE/OVPN/WireGuard:** these may be handled by RouterOS rather than the container. Container should not silently attempt to install unsupported Linux kernel interface.

## Core project responsibilities
- **Inbound Server module:** web config generator, user/keys and share links, with a real Xray-core/sing-box service in the final runnable edition.
- **Outbound Client module:** import foreign VLESS, VMess, Reality, socks, etc.
- **Transport module:** Paqet/Backhaul/GRE/OVPN/other supported managers with server/client role and documented port/NAT requirements, where possible quick remote deployment.
- **Linking/orchestration:** map inbound -> Xray outbound -> via transport -> foreign node, with automatic production of valid configs and routing, and a visual draggable graph as UI.
- **Both deployment targets:** Linux Docker primary (richer kernel and PCAP), RouterOS container secondary (feature-guarded per arch/capabilities).
- Reuse mature project tech and APIs rather than copy entire UIs. References: MHSanaei/3x-ui; pdnczone/hashem-panel; behzadea12/Paqet-Panel; hanselime/paqet MIT.
- In the UI, ask for *connection goal* and *destination* first and make routing/node wiring automatic. Manual code and terminal actions should not be required for normal operation.

## Verified supporting documentation
- 3x-ui Sanaei: https://github.com/MHSanaei/3x-ui (multi-protocol inbounds, outbound and routing, Docker).
- Xray sockopt dialerProxy: https://xtls.github.io/en/config/transports/sockopt.html
- Paqet: https://github.com/hanselime/paqet (client SOCKS5 and port forwarding).
- Xray current core: https://github.com/XTLS/Xray-core
- 3x-ui API should be inspected in its current version before choosing whether to integrate with it or embed an Xray config manager.

## Status
This is a **corrected architecture/requirements reference**, not a completed integration. The existing EMS code on the lab VM primarily stores draft configs; user traffic through Paqet/Backhaul/Xray is still not verified. Do not confuse storing links in SQLite with creating a usable outbound.
