# EMS Tunnel Manager — two targets and three jobs
## Binding decisions (2026-12-04)

**Purpose:** one small managed Linux container that supplements missing native MikroTik tunnel/proxy services. Do not start by recreating the entire x-ui UI. Start with *server configuration*, *client configuration*, and *a clear mapping of inputs to outputs*. Network engine testing and a visual drag-and-drop map come after the functional core.

### Definitions without confusing the roles
- **Server = listener:** A connection endpoint generated inside EMS that accepts an external user/client's VLESS, VMess, Reality, or permitted SOCKS/other session (after a supported Xray/sing-box core is installed). Requires a reachable IP:port or a reverse/relay arrangement.
- **Client = outbound:** EMS consumes an existing VLESS/VMess/Reality link, a locally running Paqet SOCKS5 client, or another supported external service. It dials OUTWARD, typically fine behind a consumer NAT.
- **Ingress/route:** MikroTik decides which subscriber/device enters EMS, e.g. its existing address lists and dedicated WireGuard inbound or routed VETH, while EMS maps inbound tags to the chosen outbound. Existing successful x-ui baseline: two RouterOS WireGuard client interfaces -> two container-side WireGuard inbounds -> two different VLESS/VMess outbounds.
- **Tunnel transport:** Paqet, Backhaul, OVPN, GRE, VXLAN, IPIP, etc. are not interchangeable with VLESS/VMess protocol configuration. Paqet can yield a local SOCKS5 listener; a Layer-3 GRE/IPIP interface cannot be treated as an Xray outbound without separate routing/network integration.
- **Destination server installer:** OPTIONAL later SSH installer. A UI that accepts credentials but does nothing is not "automatic install". SSH host key checking, package source verification, scoped privileges, idempotence, error logging and recovery are mandatory before a real execution button. Do not store plaintext server passwords in project configuration.

### Two independent container targets

| Behavior | Linux Docker x86_64/arm64 | RouterOS Container x86/CHR, ARM64, ARM |
|---|---|---|
| Web/admin, saved profiles and UI | Candidate built/deployed in Linux lab | Candidate OCI build only; MUST test running via VETH |
| Xray/sing-box VLESS/VMess outbound CLIENT | Architecturally suitable, not in current image | Suitable if correct architecture binary and workload fit; not yet integrated/tested |
| Xray/sing-box inbound SERVER | Suitable after integration, TLS and firewall | Conditional on public reachability or RouterOS NAT/port forwarding |
| Paqet raw-PCAP CLIENT + local SOCKS5 | Kernel/NET_RAW/PCAP, NIC/gateway/conntrack checks; not yet installed | Raw access and VETH compatibility uncertain; do not promise it works |
| TCP reverse / Backhaul | Candidate, after independently adding engine | Conditional on runtime/kernel support |
| OVPN and WireGuard | May create WG interfaces if NET_ADMIN granted; lab code exists | Prefer RouterOS **native** OVPN/WireGuard when feasible, do not duplicate inside container by default |
| GRE/IPIP/VXLAN | Linux network admin permissions, kernel module and underlay restrictions | Prefer RouterOS native transport; container kernel device creation/permissions unverified |
| Xray TUN, transparent routing, iptables, policy routing | Requires added capabilities and correct host bridge | Not a generic Docker host; VETH and RouterOS firewall/policy control are authoritative |
| data persistence | Docker named volume \`ems-tunnel-data:/data\` | RouterOS bind mount \`/data\`, external disk recommended |
| orchestrating/upgrading | Docker Compose on host; current lab 8096 | No Compose; RouterOS \`/container\`, VETH, mount, start-on-boot and import or registry image |
| supported CPU | Image build depends on target | ARM, ARM64, x86/CHR in current official docs; NOT MIPSBE/MMIPS |

### NAT and reachability is role-dependent
- Home clients *initiating* connections to a reachable foreign server (VLESS/VMess/Reality, SOCKS, many reverse transports, or Paqet Client) usually need **no home inbound port forward**. CGNAT, ISP filtering, NAT timeouts and raw packet restrictions can still break Paqet.
- A **server** inside a private home network needs port forwarding on its upstream NAT router, a public/routable address, or a relay/reverse approach. Port depends on the configured engine: Reality commonly TCP 443 *as an example*, Backhaul a chosen port such as 2022 *as an example*. A router behind CGNAT cannot simply add local port forwarding and expect it to be reachable.
- **GRE/IPIP** use IP protocol 47/4; forwarding ordinary TCP port 443 does not solve these protocols. **VXLAN** usually UDP 4789, but topology/ports are configurable.
- No "full Internet exit" is promised merely because a SOCKS5 is stored in the UI.

### Releases and current verification
- Linux base: \`Dockerfile\`, \`compose.yaml\`, existing 8096 Admin. Currently stores VLESS/VMess/etc profile drafts, WG inbound drafts, Paqet client drafts, and link/export information. **No Xray/sing-box/paqet execution core bundled today.**
- RouterOS base: \`Dockerfile.routeros\`: leaner UI/core configuration candidate; removes iperf3 and QR binary, does NOT install arbitrary packages into RouterOS itself.
- \`.github/workflows/target-images.yml\`: independently builds candidate OCI tar for \`linux/amd64\`, \`linux/arm64\`, \`linux/arm/v7\`; a Linux amd64 smoke job. GitHub build success proves image builds, not its compatibility with a real RouterOS Router.
- Actual router test requires RouterOS 7 container package and device-mode enabled with physical confirmation, suitable external disk, VETH, RouterOS firewall, and correct image architecture.
- **No overwrite or removal** of existing lab volume or Docker container while evaluating RouterOS candidate.
- *Next acceptance:* first integrate ONE genuinely executable client core (Xray/sing-box), test VLESS/Reality outbound and a local SOCKS inbound; then one server inbound with generated client config; then WG/MikroTik routing/latency/exit IP; then Paqet, reverse transport and other engines.

### Operational UI presentation
Offer deployment-target selection (Linux Docker / MikroTik RouterOS), then one of three work modes: **create server**, **import client/outbound**, or **connect ingress→outbound**. Show only controls supported by the selected target. Keep consistent tabs, draw lines between boxes on one topology canvas, and put the selected box's editor below. Do not show fictitious status/traffic.

## Trusted references
- MikroTik https://manual.mikrotik.com/docs/containers/
- MikroTik architecture support https://manual.mikrotik.com/docs/getting-started/software-specifications/feature-support-based-on-architecture/
- Original Paqet core https://github.com/hanselime/paqet
- Xray configuration https://xtls.github.io/en/config/
- sing-box inbound https://sing-box.sagernet.org/configuration/inbound/
