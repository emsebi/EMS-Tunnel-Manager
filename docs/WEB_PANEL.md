# Web panel / Lab 0.2.0
Requires Linux Docker Engine + Compose and kernel WireGuard support. The container uses NET_ADMIN within its own network namespace. Do not grant privileged or host networking.

```sh
git clone https://github.com/emsebi/EMS-Tunnel-Manager.git
cd EMS-Tunnel-Manager
sh install.sh
```

Read the generated .env locally for the admin password (never publish it). By default the UI listens only on the Docker host loopback, port 8096. For LAN access set EMS_BIND_IP to the VM's actual LAN IP and EMS_PUBLIC_URL to the real URL, then docker compose up -d. Restrict access with network firewall rules; use an HTTPS reverse proxy before transmitting admin credentials over untrusted networks. Set an internal DNS record pointing to that VM. PWA service worker requires trusted HTTPS or localhost; QR is generated locally from EMS_PUBLIC_URL. Use the browser's install/add-to-home-screen feature where supported.

Install on both authorized endpoints. Open/forward UDP 51820 on each endpoint as needed. In /admin (username admin), copy each local public key to the other node. Enter matching local/remote tunnel addresses in a dedicated subnet and peer endpoint/UDP port; apply on both. A fresh handshake may take 25 seconds or more. This build manages a single peer /32; it does not automatically configure LAN routing, NAT or MikroTik firewall. The existing tunnelctl.py remains available for the separate host-network L3 bundle. RouterOS containers, multi-transport auto-selection, failover and production end-to-end tests are not implemented by this lab build.

For real diagnostics, an authorized iperf3 server must run on the remote tunnel IP:
```sh
docker exec -it ems-tunnel-manager iperf3 -s -B 10.222.0.2
# On the other endpoint:
docker exec ems-tunnel-manager python3 diagnostics.py --peer-ip 10.222.0.2 --benchmark
```

Build/export local image:
```sh
docker compose build
docker save ems-tunnel-manager:0.2.0-lab | gzip > ems-tunnel-manager-0.2.0-lab-amd64.tar.gz
```
The GitHub Docker workflow builds and uploads an AMD64 image archive if its smoke tests pass. Import with docker load -i <archive>. No RouterOS or real peer tests are implied.
