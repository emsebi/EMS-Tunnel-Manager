# EMS Tunnel Manager — single-container / multi-path lab scenario (v0 design)

**Status: lab specification, not proven on RouterOS container.** RouterOS owns 100% of client selection and route policy. Only ONE container and ONE VETH for any number of tunneled egresses. Existing RouterOS-native GRE/OVPN routes remain untouched.

## Topology

- RouterOS bridge to container: `br-ems` = `10.250.0.1/24`.
- Container: `veth-ems` = `10.250.0.2/24`, default gateway `10.250.0.1`.
- Two RouterOS *path identifiers*, assigned via SNAT on traffic explicitly routed to EMS: `10.250.0.10` = Tunnel 1, `10.250.0.20` = Tunnel 2.
- Container tunnel 1: `tun1` (example WireGuard / TUN-backed gateway), tunnel 2: `tun2` (example VLESS with a TUN/transparent IP adapter).
- Client selection is **ONLY** RouterOS address-list -> mangle routing-mark -> `EMS` table. On MikroTik other mangle rules for GRE and OVPN retain their separate route tables.

## Important: router alias identity and NAT

`10.250.0.10` and `.20` are **NAT source identities**, not remote next-hop addresses. Use specific `src-nat` rules on RouterOS after routing is selected so all packets are sent to the same `10.250.0.2` gateway and the engine chooses an egress from the translated source. Return packets destined for the SNAT addresses arrive at RouterOS and conntrack reverses translation. **Don't use an IP from 172.32.0.0/16**: it is not RFC1918.

## Illustrative RouterOS 7 lab setup

Before pasting: review overlapping subnets, existing routing tables/rule priority, NAT order, input/forward policy, FastTrack, interface list, connected routes, and live backup; use Safe Mode. This script is an **illustrative isolated lab skeleton**, not a drop-in production migration.

```routeros
/interface/bridge/add name=br-ems comment="EMS tunnel lab"
/interface/veth/add name=veth-ems address=10.250.0.2/24 gateway=10.250.0.1
/interface/bridge/port/add bridge=br-ems interface=veth-ems
/ip/address/add address=10.250.0.1/24 interface=br-ems
/routing/table/add name=to-ems fib
/ip/route/add dst-address=0.0.0.0/0 gateway=10.250.0.2@main routing-table=to-ems comment="EMS gateway"
/ip/firewall/address-list/add list=EMS-T1 address=192.168.1.10
/ip/firewall/address-list/add list=EMS-T2 address=192.168.1.20
```

### Policy rules (after excluding connected/local/private destinations and other routing marks)

Do not override existing OVPN/GRE mark-routing rules. Position the following **only** in an administrator-chosen place among existing prerouting rules. A dedicated skip/bypass destination list (`EMS-BYPASS`) must be prepared for your reachable private networks, router service networks and underlay tunnel endpoints. Use exclusive source group membership.

```routeros
/ip/firewall/mangle/add chain=prerouting src-address-list=EMS-T1 dst-address-list=!EMS-BYPASS dst-address-type=!local action=mark-routing new-routing-mark=to-ems passthrough=no comment="EMS route group 1"
/ip/firewall/mangle/add chain=prerouting src-address-list=EMS-T2 dst-address-list=!EMS-BYPASS dst-address-type=!local action=mark-routing new-routing-mark=to-ems passthrough=no comment="EMS route group 2"
/ip/firewall/nat/add chain=srcnat src-address-list=EMS-T1 out-interface=br-ems action=src-nat to-addresses=10.250.0.10 comment="EMS ingress tunnel 1 ID"
/ip/firewall/nat/add chain=srcnat src-address-list=EMS-T2 out-interface=br-ems action=src-nat to-addresses=10.250.0.20 comment="EMS ingress tunnel 2 ID"
```

**Verify out-interface for NAT** on RouterOS! Forwarded L3 packets exit via bridge `br-ems` in this topology, not necessarily via member `veth-ems`. Rules must precede general srcnat masquerade. RouterOS conntrack tracks return translation. Do not put the same user in two EMS-T lists. Do **not** add catch-all masquerade on `br-ems`.

**Critical boundary:** this lab route points at the container irrespective of tunnel status. If its specific tunnel is down, the container **must drop** that labeled traffic (fail closed), not forward on `eth0` to RouterOS and create a route loop.

### Linux network dataplane design inside SINGLE container

Linux `ip rule from` selects the egress based on SNAT identity; separate TUN engines must actually deliver full IP packets. The `ip route` examples below require privileges and existing tunnel adapters and are **NOT** asserted to work in RouterOS container without real tests:

```sh
ip rule add from 10.250.0.10/32 table 101 priority 1101
ip rule add from 10.250.0.20/32 table 102 priority 1102
ip route add default dev tun1 table 101
ip route add default dev tun2 table 102
```

RouterOS veth `10.250.0.1` is the container's ONLY default gateway for **underlay** traffic (connect to remote tunnel servers). For tunneled forwarding, container's route to `10.250.0.0/24` over eth0 is direct; to avoid off-link route confusion, ensure reverse route to SNAT identities stays on eth0. This is *not* sufficient by itself: need IP forwarding, firewall egress blocks to underlay, engine-specific NAT/route rules, routing-exception tests, and conntrack validation. `ip rule from` may also match tunnel-generated replies; ensure the dataplane properly classifies forwarding vs locally originated endpoint traffic.

### Tests, in order

1. Container DNS/underlay and authenticated management access via VETH; only one instance.
2. Each tunnel independently establishes, probe with actual UDP/TCP to destination, latency/loss/throughput comparison.
3. Identify packets at container eth0: source `.10` vs `.20` and verify egress on tun1/tun2 with packet captures.
4. Verify replies return to 192.168.1.10/.20 with MikroTik conntrack, no traffic leaks to WAN, no routing loops.
5. Disable tun1: group 1 drops, group 2 keeps working; native OVPN/GRE unaffected.
6. Reboot persistence, memory and CPU under load; test on CHR, x86, ARM32, ARM64 **individually**.

### Why not DSCP first?

DSCP can avoid identity NAT but needs router to rewrite DSCP per class and container to translate DSCP into a Linux mark (tc/nft/iptables, subject to kernel and container privilege support). Verify end-to-end first. Unlike DSCP, the SNAT source can be matched using plain `ip rule` on Linux (if namespace routing is permitted).

### Alternate TCP-only mode

RouterOS `Socksify` supports multiple SOCKS5 upstream services and selection by NAT policy; ideal as a lighter TCP-only route towards proxy-backed VLESS/VMess, but it does not provide a complete L3 UDP/GRE/L2 gateway.

## Hard blockers to resolve before declaring production support

- RouterOS container kernel capabilities for TUN, NET_ADMIN, ip rules, nftables/iptables, user-space network stacks; no assumptions.
- VLESS/VMess/Backhaul are transports/proxies; not automatically full-IP L3 interfaces. A transparent adapter is required.
- Correct L3 egress and return path, packet MTU/MSS handling, IPv6 behavior, DNS routing and leak protection.
- Actual target CPU images and storage/CPU/RAM measurement.
