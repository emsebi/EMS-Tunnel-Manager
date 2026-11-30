# EMS Tunnel Manager — UI-first phases and persistent-tunnel backlog

## Current UI milestone: inbound labels -> selected outbound

- One **output profile** is defined separately: e.g. Germany / Tunnel-01 / Xray VLESS Reality / raw URL or JSON.
- One **inbound identity** has: display name, marker type, exact marker value, enabled design flag, optional note and selected output profile.
- Supported draft marker types: SNAT source IP, DSCP 0–63, MikroTik Address List, source CIDR, MikroTik routing-mark, interface/VETH, VLAN, TCP/UDP listener port and custom string.
- Multiple inputs may point to the same output profile. A given type+value marker is unique and may select only one output profile.
- Saving/updating/removing a profile does not wipe the saved inbound definitions. If a referenced outbound is removed, route remains but becomes **unassigned**.
- This is UI/state persistence only. RouterOS-specific labels such as Address List or routing-mark are **not transmitted inside IP packets** without deliberate tagging; nothing in this milestone applies packet rules.
- CRUD authorization: existing admin login + CSRF protections. Sensitive proxy raw links remain admin-only.

## NEXT: long-lived connection and advanced multiplexing (not part of current acceptance)

After the user has reviewed and approved the admin UI, add a separate **Persistent Tunnels / Engines** section, referencing concepts from Hiddify panels but validating each runtime separately:

1. **Xray / sing-box integration** for VLESS, VMess, TLS/REALITY, WebSocket, gRPC and supported transports; launch, config validation, restart/reload, error logs and health from actual core processes.
2. **Long-running tunnel / service lifecycle** with reconnect, watchdog, persist across reboots, keepalive, health checks, and explicit fail-closed routing (no quiet WAN fallback).
3. **TCP Mux / multiplexing** per supported transport/core: expose only parameters that the installed core actually supports; show stream limits, session status and logs. Mux is NOT itself a tunnel protocol.
4. **Split Tunnel / split routing** with policy include/exclude and per-input outbound selection; confirm whether it is implemented on RouterOS or in the container and avoid duplicated user ACLs.
5. Additional persistent transports (e.g. Backhaul/BackPack) assessed per architecture and actual core support. Do not claim unavailable engines work merely because options appear in the UI.
6. Per-path real connectivity: tested handshake, real endpoint IP, ping/latency where meaningful, TCP/UDP connectivity, iperf3 throughput only with authorized server, real counters and clean stop/start.
7. Test on user's MikroTik CHR and Linux Docker lab with a known-good destination, including 2 simultaneous exits and graceful disconnection.

**Acceptance ordering:** Admin UX and save/edit/mapping behavior → user feedback → runtime integration → VM/RouterOS lab verification.
