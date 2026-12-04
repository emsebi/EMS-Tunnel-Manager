# Reference projects and implementation ownership

These three references were explicitly selected by the project owner. Read them BEFORE designing a replacement feature; reuse documented interfaces and independently developed MIT-compatible components rather than rewriting mature engines.

| Reference | GitHub | Primary learning purpose |
| --- | --- | --- |
| 3x-ui (MHSanaei) | https://github.com/MHSanaei/3x-ui | Xray-core server/inbound provisioning, client subscriptions, outbounds, routing/inbound tags, link import and UI conventions |
| Hashem Panel (pdnczone) | https://github.com/pdnczone/hashem-panel | Persistent inter-server tunnels, Backhaul/multiplexing/reverse transport management, orchestration and setup workflows |
| Paqet Panel (behzadea12) | https://github.com/behzadea12/Paqet-Panel | Paqet Client/Server UX, configuration collection, connectivity diagnostics, paired nodes and one-click operations |

Underlying primary technical specifications and engines:
- Xray-core / XTLS: https://github.com/XTLS/Xray-core
- sing-box: https://github.com/SagerNet/sing-box
- paqet MIT core: https://github.com/hanselime/paqet

## Which capabilities EMS must support

1. **Server config generator**: GUI creates a supported listener/inbound and provides a verified client config or share URL/QR. Actual core processes are required before saying the server is ready.
2. **Client of external configs**: GUI imports VLESS/VMess/Reality, SOCKS and managed local transport output; routes assigned MikroTik ingress identities to a selected outbound.
3. **Persistent tunnels**: Paqet, Backhaul, other supported reverse/tunnel services have setup/connection status/restore in same UI; no shell commands for normal users after initial device install.
4. **Topology UI**: constant top tabs, visual small draggable nodes and connectors for Input → Config/Bridge → Outbound/Tunnel → Destination; selected node editor below. Traffic values appear only if obtained from a real daemon.
5. **Deploy targets**: Linux Docker and MikroTik RouterOS Container are different targets; hardware/kernel/architecture and raw-socket limitations can prevent some engines from running on RouterOS.

## Source licensing and safety

3x-ui, Hashem Panel and Paqet Panel are *references*, not permission to copy their implementation. Check each repository file's current LICENSE and dependencies before importing any code. In particular, the Paqet Panel repository has proprietary licensing; its user interface and released panel binary must not be bundled or copied into EMS without explicit permission. The paqet core has MIT licensing. If linking to other products, state these are independent projects.

## Status, not roadmap inflation

Presently EMS stores profile/connection drafts and exports some configurations but does **not** bundle a working Xray/sing-box/Paqet core. Do not represent unimplemented client/server or NAT traversal functionality as working. Operational testing must be separate and real.

Use these as the canonical project references instead of asking the owner to restate them.
