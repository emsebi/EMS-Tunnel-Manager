# RouterOS-first: no Iran middle VPS, local VETH instead of WireGuard to Linux

## Goal and priority (2026-12-04)
The goal is a MikroTik router (including LTE / carrier NAT when possible) directly using Germany remote egress with *no separate Iran VPS or Linux VM*. Candidate: RouterOS 7 container runtime on the router, connected over its *internal VETH* bridge to RouterOS policy routing, with a native encapsulation/transparent proxy engine in the container.

A local RouterOS-to-Container VETH subnet is **not an Internet-facing VPN**. It avoids blocking/limitations on a separate WireGuard/OVPN hop from router to Linux host. The external client-to-Germany tunnel/proxy remains vulnerable to network filtering and must be tested independently. Device must have a supported Container architecture; existing RB450G/MIPSBE cannot use RouterOS Container, while CHR x86_64/ARM/ARM64 targets may.

## Operator's previously tested modes
1. **Paqet SOCKS5 mode**: Paqet client presents `127.0.0.1:1080` for proxy egress (single remote server in user's earlier experience).
2. **Paqet TCP port forward mode**: Local `127.0.0.1:444` forwarded to VLESS/Reality listener on Germany server `remote:444`; Xray outbound points to loopback port 444 but retains VLESS identity, Reality server name/public key/short ID/fingerprint and HTTP Host as appropriate. The operator used this mode with multiple destinations. **Important: current upstream paqet example/client.yaml.example documents socks5 and forward simultaneously; separate destinations can be mapped through more than one forward. Do NOT encode SOCKS-versus-forward as mutually exclusive purely based on destination count.** Verify actual Paqet-Panel-specific behavior at integration.
3. **Xray inbound to egress**: local client VLESS/VMess connections or MikroTik WireGuard inbound to x-ui; x-ui inboundTag routes to selected VLESS/VMess outboundTag. This was previously proven using a separate Linux container.
4. **No local WireGuard hop if colocated**: policy-route RouterOS client packet into internal VETH L3 interface, then a container transparent TCP/UDP dispatcher/bridge with fail-closed handling to selected remote SOCKS or Xray outbound.

## Most important technical gap
**Paqet SOCKS5 is a transport endpoint, not a full IP interface.** RouterOS cannot simply set default gateway to `127.0.0.1:1080`. The container must implement suitable transparent proxy/tun2socks/TUN-routing or policy redirect (requires kernel support, capabilities, TCP/UDP compatibility), or the router can originate supported apps via proxy mechanisms. Per-group steering should remain RouterOS owned; endpoint NAT/routing must preserve return paths and avoid loops. Verify firewall, FastTrack exclusions, DNS flow and leakage on actual CHR; do not claim implementation completed.
If only TCP forward is available, it forwards a specific remote port; not a general Internet gateway by itself. Xray can still consume the forwarded local port as the endpoint of an authorized VLESS/Reality tunnel.

## Transport modes and NAT requirements
- **Paqet outbound client**: Home behind NAT generally does not require incoming forwarded port; remote Paqet server must be publicly reachable on its listen port. Uses PCAP/raw TCP requiring NIC/gateway MAC and raw-packet privileges, especially uncertain on RouterOS Container VETH.
- **VLESS/VMess/Reality client**: Usually work behind standard NAT if remote listener reachable. Foreign endpoint IP may be filtered; Paqet or other carrier can bridge that reachability.
- **Backhaul/reverse**: home side as outward initiator often does not need a home public IP; external relay/listener must be reachable. Must assess selected role/transport.
- **GRE/IPIP**: IP protocols 47/4, not TCP 443 / 2022; conventional CGNAT can break them without a relay/NAT behavior. They do not universally require both peers to have public IP, but a routable peer and return-path/NAT support are mandatory.
- **OVPN**: RouterOS native client auth constraints can differ from cert-only server configs; do not use it as a universal solution for the local hop.
- **Public IP on both ends is NOT universally required for tunnels**. Requirement depends on client/server orientation, whether connection initiates outbound, protocol and NAT. A *server* behind CGNAT typically needs a reachable relay or other solution.

## Device targets
- **CHR x86_64**: best first RouterOS native Container test environment; RouterOS handles policy routing and VETH, CPU/memory can support lab testing.
- **ARM64**: first candidate for physical router if ample RAM/storage.
- **ARM32**: possible with container support, binaries may be limited and performance constrained.
- **MIPSBE/MMIPS/RB450G**: no native Container package; fallback Linux host or hardware replacement.
- UI always stays light, one consistent node/connection dashboard, with capability-specific notices rather than pretending unsupported engines work.

## Acceptance sequence
1. Build and boot basic EMS router container image, VETH 10.250.0.2/24 to RouterOS gateway 10.250.0.1, verify Admin HTTP and persistent storage (do not modify other projects).
2. Test Xray/sing-box VLESS client **from same router container** to known reachable destination. Validate external exit.
3. Test Paqet client as SOCKS5 and separately TCP forwarding over raw TCP from RouterOS Container; capture/confirm MAC/PCAP and packet return. Refuse to claim compatibility until proven.
4. Route ONE RouterOS-selected lab host via L3 VETH to transparent engine; fail-closed, FastTrack/DNS/UDP checks and observed exit IP.
5. Test behind household NAT and LTE/CGNAT.
6. Add one-click remote server provisioning with explicit trusted-SSH-host confirmation and scoped secrets; no automatic unsafe password handling.
7. Only after 1–6 show real throughput, latency and connected status; no invented metrics.

## Data cost
Removing Iran VPS eliminates a separately billed machine and its network traffic, but end-to-end bytes on user ISP and Germany server still incur traffic. Tunneling adds overhead; one GB user payload is NOT necessarily billed as three identical 1 GB charges at all providers (depends on metering and direction), and ingress/egress may be charged differently.

References:
- https://manual.mikrotik.com/docs/containers/
- https://manual.mikrotik.com/docs/containers/veth/
- https://manual.mikrotik.com/docs/getting-started/software-specifications/feature-support-based-on-architecture/
- https://github.com/hanselime/paqet/blob/master/example/client.yaml.example
- https://manual.mikrotik.com/docs/cli-reference/interface/ovpn-client/
