# EMS Tunnel Manager — four sections

This replaces the previous nine-menu navigation on port 8096. Existing records and legacy routes are kept. No server passwords or lab IP addresses belong in this public repository.

- Users: connection profiles (inbound protocol, listener, transport, security) and named users assigned to them.
- Tunnels: the upstream transport owns its configuration. Paqet (SOCKS or multiple forwards, or both) writes client/server YAML; Backhaul writes client/server TOML; existing WireGuard pair manager remains available. The files are saved under the data volume, not executed automatically.
- Outputs: import a destination share link and override its dial address/port separately from its TLS server identity. An active Xray SOCKS path can be tested using real HTTPS. Traffic counters and throughput tests must be connected to real measurement sources.
- Routing: per-user override before profile default. Xray-native rules use inboundTag, user, outboundTag; the first outbound is blackhole in the generated candidate. No parallel routing engine.

Status: configuration-generation candidate, not an end-to-end live release. WireGuard/OpenVPN inbound adapters, Paqet/Backhaul process lifecycle and deployment, Xray inbound config validation/application, client exports, transport editing, native-network transport types and real speed/traffic counters remain to be implemented/verified. Do not claim a saved profile is an active connection. Do not automatically modify an existing running deployment until tests pass and its data is backed up.

Upstream interfaces:
- https://xtls.github.io/en/config/routing/
- https://github.com/MHSanaei/3x-ui/blob/main/docs/content/docs/en/operations/outbounds-routing.mdx
- https://github.com/hanselime/paqet/tree/master/example
- https://github.com/Musixal/Backhaul#readme
