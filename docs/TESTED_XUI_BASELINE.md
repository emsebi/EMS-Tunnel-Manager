# Tested baseline — lightweight x-ui replacement (2026-12-01)

## Verified previously by the operator (NOT yet retested on EMS)
The user previously ran x-ui in a Docker container on MikroTik. They configured **two independent outbound proxy configurations** (e.g. VLESS / VMess / Reality). Then they created **two WireGuard INBOUND interfaces in x-ui**, exported those WireGuard client configurations, and imported them into MikroTik RouterOS. MikroTik connected through both WG clients to x-ui. In the x-ui routing panel each WireGuard inbound was assigned to a **different PROXY outbound**, so RouterOS client traffic exited via the corresponding foreign proxy server.

Core traffic flow:

\`\`\`text
MikroTik: selected traffic
    |          |
    WG Client 1           WG Client 2
    |                         |
    v                         v
EMS container: WG Inbound 1   WG Inbound 2
    |                         |
    routing(inboundTag=wg-in-1) routing(inboundTag=wg-in-2)
    |                         |
    VLESS / REALITY outbound  VMess / other proxy outbound
    |                         |
    Remote Internet exit A    Remote Internet exit B
\`\`\`

**WireGuard in this scenario is the transport from MikroTik INTO the local container, NOT the exit to the foreign server.** Local RouterOS retains policy on which users or traffic are sent into each WireGuard interface; Docker does not hold user lists. Previous separate prototype \`multipath.py\` used WireGuard as the outbound transport, which was not this requirement. Do not remove prior experiments/data, but exclude them from the new primary UI and prioritization.

## UI deliverable before dataplane tests
1. Outbound profiles: lightweight VLESS, VMess, Trojan, Reality/TLS transports and raw Xray/sing-box link/JSON import; CRUD in existing Admin.
2. Dedicated WireGuard **inbound** drafts: unique name + listen UDP port + server/client WG tunnel IPs + hostname reachable by RouterOS, automatically created two-side keys, selected saved outbound profile, optional disable/note, protected \`.rsc\` RouterOS client export.
3. Render a readable inbound → outbound table and inbound tag \`wg-in-ID\`; several WG inbounds may share the same outbound.
4. Save all settings in persistent Docker volume. No generated status/latency/throughput and no live NAT/Mangle/route changes at this stage.
5. Keep same panel address \`http://10.1.1.5:8096/admin\` on current lab, preserve existing admin credentials and prior project data. Source code must be portable and not hardcode the lab IP.

## Later integration / validation
- Confirm installed Xray-core/sing-box supports WG inbound and routing via inbound tags; create runtime config from saved drafts, validate the core, implement process lifecycle/health/reconnect.
- Test MikroTik WG handshakes, two separate external exit IPs, DNS, MTU, return path, fail-closed routing, logs and bandwidth at both ends.
- Add additional long-lived transports, reverse / backhaul and Hiddify capabilities, including TCP Mux / XHTTP-XMUX and split tunneling. Core-specific settings must not be mixed: WireGuard inbound, TCP multiplexing and split routing are three distinct functional layers.
- Keep optional bare-Linux Docker mode separate from MikroTik RouterOS Container limitations.
- The operator has not yet retested the EMS implementation. The prior successful x-ui scenario is a user-provided reference baseline, not a demonstration of EMS functionality.
