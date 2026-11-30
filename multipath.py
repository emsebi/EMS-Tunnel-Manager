"""Multiple named WireGuard links in one container; no client policy stored here.

This module provisions a *pair* of WireGuard endpoints with distinct keypairs
and keeps configuration on the existing persistent /data volume. No route is
added to MikroTik, no generic user-to-tunnel assignment, and no WAN fallback.
"""
import base64
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import threading
import time
import policyctl

NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,30}$")
HOST = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9.-]{0,251}$")
PORT_START = 51820
LIMIT = 20
LOCK = threading.RLock()


def invoke(*argv, timeout=12, input=None):
    return subprocess.run(argv, input=input, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, timeout=timeout,
                          check=True).stdout.strip()


def root(data):
    path = Path(data) / "tunnels"
    path.mkdir(parents=True, exist_ok=True)
    return path


def profiles(data):
    result = []
    for path in sorted(root(data).glob("wg*.json")):
        try:
            item = json.loads(path.read_text())
            if item.get("interface", "") == path.stem:
                result.append(item)
        except (ValueError, OSError):
            continue
    return result


def validate(name, host, port, local, remote):
    if not NAME.fullmatch(name):
        raise ValueError("Name: letters, digits, _ and - only")
    if not HOST.fullmatch(host) or ".." in host or host.endswith("."):
        raise ValueError("Invalid destination address")
    port = int(port)
    if port < 1 or port > 65535:
        raise ValueError("Invalid destination UDP port")
    a = ipaddress.IPv4Interface(local)
    b = ipaddress.IPv4Address(remote)
    if a.network.prefixlen > 30 or b not in a.network or b == a.ip or b in (a.network.network_address,a.network.broadcast_address):
        raise ValueError("Use two distinct host addresses in the same /30 or larger subnet")
    return port, a, b


def keypair():
    private = invoke("wg", "genkey")
    if len(base64.b64decode(private, validate=True)) != 32:
        raise ValueError("WireGuard key generation failed")
    public = invoke("wg", "pubkey", input=private + "\n")
    return private, public


def init_pair(data, *, name, host, port, local, remote):
    """Create both endpoint configs, then wait for operator to deploy remote side.

    One-time export of remote conf is sensitive! Protected by admin auth and LAN HTTPS.
    """
    port, a, b = validate(name, host, port, local, remote)
    with LOCK:
        existing = profiles(data)
        if any(x["name"] == name for x in existing):
            raise ValueError("Tunnel name already exists")
        if len(existing) >= LIMIT:
            raise ValueError("Maximum number of WireGuard profiles reached")
        ips = {ipaddress.ip_interface(x["local"]).network for x in existing}
        if a.network in ips:
            raise ValueError("Tunnel subnet already in use")
        slot = next((i for i in range(1, LIMIT + 1)
                     if all(x["interface"] != f"wg{i}" for x in existing)), None)
        iface = f"wg{slot}"
        local_listen = PORT_START + slot
        local_private, local_public = keypair()
        remote_private, remote_public = keypair()
        # Each router-selected path is represented by a virtual SNAT source.
        source_id = str(policyctl.identity(slot))
        # Full tunnel IP breakout: RouterOS routes to the shared container gateway.
        local_text = (
            "[Interface]\n"
            f"Address = {a}\nListenPort = {local_listen}\n"
            f"PrivateKey = {local_private}\nTable = off\n\n"
            "[Peer]\n"
            f"PublicKey = {remote_public}\n"
            f"AllowedIPs = 0.0.0.0/0\n"
            f"Endpoint = {host}:{port}\n"
            "PersistentKeepalive = 25\n"
        )
        remote_text = (
            "[Interface]\n"
            f"Address = {b}/{a.network.prefixlen}\n"
            f"ListenPort = {port}\n"
            f"PrivateKey = {remote_private}\n"
            f"PostUp = iptables -A FORWARD -i %i -s {source_id}/32 -j ACCEPT\n"
            f"PostUp = iptables -A FORWARD -o %i -d {source_id}/32 -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT\n"
            f"PostUp = iptables -t nat -A POSTROUTING -s {source_id}/32 -j MASQUERADE\n"
            f"PostDown = iptables -t nat -D POSTROUTING -s {source_id}/32 -j MASQUERADE\n"
            f"PostDown = iptables -D FORWARD -o %i -d {source_id}/32 -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT\n"
            f"PostDown = iptables -D FORWARD -i %i -s {source_id}/32 -j ACCEPT\n\n"
            "[Peer]\n"
            f"PublicKey = {local_public}\n"
            f"AllowedIPs = {a.ip}/32, {source_id}/32\n"
            "PersistentKeepalive = 25\n"
        )
        path = root(data)
        meta = {"name": name, "interface": iface, "local": str(a),
                "remote": str(b), "endpoint": host, "remote_port": port,
                "listen_port": local_listen, "created": int(time.time()),
                "source_identity": source_id, "egress_mode": "full-ip",
                "remote_ready": False, "desired_up": False}
        outputs = {path / f"{iface}.conf": local_text,
                   path / f"{iface}.remote.conf": remote_text,
                   path / f"{iface}.json": json.dumps(meta, indent=2)}
        created = []
        try:
            for dest, text in outputs.items():
                fd = os.open(dest, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                created.append(dest)
                with os.fdopen(fd, "w") as f:
                    f.write(text)
        except BaseException:
            for dest in created:
                dest.unlink(missing_ok=True)
            raise
        return meta


def item(data, iface):
    if not re.fullmatch(r"wg(?:[1-9]|1[0-9]|20)", iface):
        raise ValueError("Invalid interface")
    entry = root(data) / (iface + ".json")
    if not entry.is_file():
        raise ValueError("Tunnel not found")
    return json.loads(entry.read_text())


def export_remote(data, iface):
    item(data, iface)
    return (root(data) / (iface + ".remote.conf")).read_text()



def destination_script(data, iface):
    """Produce a reviewable Ubuntu/Debian setup script for the destination server.

    Contains a private key. Serve exclusively through authenticated admin HTTPS.
    No remote SSH or arbitrary script execution is done by the panel.
    """
    meta = item(data, iface)
    conf = export_remote(data, iface)
    name = "wgems" + iface[2:]
    target = "/etc/wireguard/" + name + ".conf"
    marker = "EMS_WG_CONFIG_" + secrets.token_hex(8)
    return (
        "#!/bin/sh\nset -eu\n"
        "# EMS Tunnel Manager destination bootstrap — Ubuntu/Debian\n"
        "# CONTAINS PRIVATE KEY: keep this file secret, delete after installation.\n"
        "[ \"$(id -u)\" -eq 0 ] || { echo 'Run as root' >&2; exit 1; }\n"
        "command -v apt-get >/dev/null || { echo 'Requires apt-get (Debian/Ubuntu)' >&2; exit 1; }\n"
        "apt-get update\napt-get install -y wireguard iproute2 iputils-ping iperf3 iptables\n"
        "install -d -m 700 /etc/wireguard\n"
        "printf 'net.ipv4.ip_forward = 1\\n' > /etc/sysctl.d/90-ems-tunnel-forward.conf\n"
        "sysctl -p /etc/sysctl.d/90-ems-tunnel-forward.conf\n"
        f"[ ! -e {target} ] || {{ echo 'Config already exists: {target}' >&2; exit 1; }}\n"
        "umask 077\n"
        f"cat > {target} <<'{marker}'\n{conf}{marker}\n"
        f"chmod 600 {target}\n"
        f"systemctl enable --now wg-quick@{name}\n"
        "echo 'WireGuard service started. Verify firewall UDP port and remote handshake.'\n"
        f"echo 'Tunnel name: {meta['name']}; peer IP: {meta['remote']}'\n"
        f"echo 'For bandwidth test on authorized peer: iperf3 -s -B {meta['remote']}'\n"
    )

def local_conf(data, iface):
    item(data, iface)
    return root(data) / (iface + ".conf")


def is_up(iface):
    try:
        invoke("wg", "show", iface, "public-key", timeout=4)
        return True
    except (OSError, subprocess.SubprocessError):
        return False



def save_desired(data, iface, desired):
    path = root(data) / (iface + ".json")
    meta = item(data, iface)
    meta["desired_up"] = bool(desired)
    tmp = path.with_suffix(".json.new")
    fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump(meta, stream, indent=2)
    tmp.replace(path)


def recover(data):
    """Boot restoration: install blocking tables first, then desired tunnels."""
    failures = []
    for profile in profiles(data):
        iface = profile["interface"]
        if profile.get("egress_mode") != "full-ip":
            continue
        try:
            policyctl.ensure_fail_closed(iface)
            if profile.get("desired_up"):
                start(data, iface)
        except (OSError, ValueError, subprocess.SubprocessError) as err:
            failures.append((iface, str(err)))
    return failures

def start(data, iface):
    conf = local_conf(data, iface)
    if is_up(iface):
        return "Already running"
    policyctl.ensure_fail_closed(iface)
    invoke("wg-quick", "up", str(conf), timeout=20)
    try:
        policyctl.activate(iface)
    except (OSError, subprocess.SubprocessError):
        invoke("wg-quick", "down", str(conf), timeout=20)
        raise
    save_desired(data, iface, True)
    return "Started; source-identity routing enabled, waiting for handshake"


def stop(data, iface):
    conf = local_conf(data, iface)
    policyctl.deactivate(iface)
    save_desired(data, iface, False)
    if not is_up(iface):
        return "Already stopped; source traffic blocked"
    invoke("wg-quick", "down", str(conf), timeout=20)
    return "Stopped"


def telemetry(data, iface):
    entry = item(data, iface)
    result = {"interface": iface, "state": "stopped", "handshake_age": None,
              "rx_bytes": 0, "tx_bytes": 0, "peer_ip": entry["remote"]}
    if not is_up(iface):
        return result
    result["state"] = "waiting"
    try:
        raw = invoke("wg", "show", iface, "dump", timeout=4).splitlines()
        if len(raw) > 1:
            cols = raw[1].split("\t")
            if len(cols) >= 8:
                stamp = int(cols[4])
                if stamp:
                    result["handshake_age"] = max(0, int(time.time()) - stamp)
                result["rx_bytes"] = int(cols[5])
                result["tx_bytes"] = int(cols[6])
                if result["handshake_age"] is not None and result["handshake_age"] <= 180:
                    result["state"] = "connected"
    except (OSError, ValueError, subprocess.SubprocessError):
        result["state"] = "unknown"
    return result


def test(data, iface, *, bandwidth=False):
    """Explicitly probe remote peer. Throughput needs iperf3 -s on peer."""
    entry = item(data, iface)
    if not is_up(iface):
        return {"error": "Tunnel interface is not active"}
    ip = entry["remote"]
    result = {"interface": iface, "peer_ip": ip, "ping": None,
              "bandwidth_mbps": None, "notes": []}
    try:
        output = invoke("ping", "-I", iface, "-c", "3", "-W", "2", ip, timeout=12)
        match = re.search(r"rtt min/avg/max/mdev = ([\d.]+)/([\d.]+)/", output)
        result["ping"] = float(match.group(2)) if match else None
        result["ping_raw"] = output[-800:]
    except (OSError, subprocess.SubprocessError):
        result["notes"].append("Ping failed: check server-side WireGuard/ICMP firewall.")
    if bandwidth:
        try:
            output = invoke("iperf3", "-c", ip, "-t", "4", "-J", timeout=15)
            obj = json.loads(output)
            result["bandwidth_mbps"] = round(
                obj["end"]["sum_received"]["bits_per_second"] / 1e6, 2)
        except (OSError, KeyError, ValueError, subprocess.SubprocessError):
            result["notes"].append("Bandwidth requires iperf3 server on remote tunnel IP: iperf3 -s.")
    return result
