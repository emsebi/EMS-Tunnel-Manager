"""Linux policy routing for RouterOS-provided SNAT path IDs.

A deterministic source-IP -> table -> WireGuard interface mapping; NO client
accounts or address lists are configured here. Fail-closed on missing tunnel.
"""
import ipaddress
import re
import subprocess

BASE_TABLE = 100
BASE_PRIORITY = 1100
BRIDGE = ipaddress.ip_network("10.250.0.0/24")


def identity(slot):
    if not isinstance(slot, int) or not 1 <= slot <= 20:
        raise ValueError("Invalid tunnel slot")
    return ipaddress.IPv4Address(int(BRIDGE.network_address) + slot * 10)


def slot_from_interface(iface):
    match = re.fullmatch(r"wg([1-9]|1[0-9]|20)", iface)
    if not match:
        raise ValueError("Not a managed WireGuard interface")
    return int(match.group(1))


def command(*argv):
    return subprocess.run(argv, check=True, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, timeout=8).stdout


def rule_exists(identity_address, table, priority):
    rules = command("ip", "-4", "rule", "show")
    return any(re.match(r"^\s*" + str(priority) + r":\s+from\s+" +
                        re.escape(str(identity_address)) + r"(?:/32)?\s+lookup\s+" +
                        str(table) + r"\b", line) for line in rules.splitlines())


def ensure_fail_closed(iface):
    """Install unreachable route before marking any traffic to that table."""
    slot = slot_from_interface(iface)
    table, priority = BASE_TABLE + slot, BASE_PRIORITY + slot
    address = identity(slot)
    # Unreachable default forbids an implicit fallback into the host main table.
    command("ip", "-4", "route", "replace", "unreachable", "default",
            "table", str(table), "metric", "427")
    if not rule_exists(address, table, priority):
        command("ip", "-4", "rule", "add", "from", str(address) + "/32",
                "table", str(table), "priority", str(priority))
    return {"source":str(address), "table": table, "priority": priority}


def activate(iface):
    info = ensure_fail_closed(iface)
    command("ip", "-4", "route", "replace", "default", "dev", iface,
            "table", str(info["table"]), "metric", "10")
    return info


def deactivate(iface):
    """Never allow traffic to fall back to the normal WAN default route."""
    info = ensure_fail_closed(iface)
    try:
        command("ip", "-4", "route", "del", "default", "dev", iface,
                "table", str(info["table"]), "metric", "10")
    except subprocess.CalledProcessError:
        pass  # The interface may already be gone. Unreachable route remains.
    return info


def routing_preview(iface):
    slot = slot_from_interface(iface)
    return {"interface":iface, "identity":str(identity(slot)),
            "table":BASE_TABLE + slot, "gateway":"10.250.0.2",
            "router_bridge":"10.250.0.1",
            "note":"MikroTik chooses users; SNAT only selected flows to this identity."}


def routeros_template(profiles):
    """Review-only RouterOS 7 skeleton; no user-IP data is held in Docker."""
    lines = [
        "# EMS Tunnel Manager: REVIEW BEFORE APPLYING ON ROUTEROS 7.",
        "# For RouterOS Container mode, first configure VETH at 10.250.0.2/24,",
        "# VETH gateway 10.250.0.1 and bridge br-ems.",
        "# Existing GRE/OVPN, LAN bypass, policy order and FastTrack remain yours.",
        "# These commands never run automatically on a router.",
        "/routing/table/add name=to-EMS fib",
        "/ip/route/add dst-address=0.0.0.0/0 gateway=10.250.0.2@main routing-table=to-EMS",
        "# Populate EMS-BYPASS with local and other site-to-site networks.",
        "/ip/firewall/address-list/add list=EMS-BYPASS address=10.0.0.0/8",
        "/ip/firewall/address-list/add list=EMS-BYPASS address=172.16.0.0/12",
        "/ip/firewall/address-list/add list=EMS-BYPASS address=192.168.0.0/16",
        "# Add user IPs to each EMS-WG<N> address list using YOUR RouterOS scripts.",
        "# The next rules should be placed AFTER existing direct/GRE/OVPN priorities.",
        "# Exempt selected EMS flows from FastTrack; keep conntrack active.",
    ]
    for item in profiles:
        iface = item["interface"]
        slot = slot_from_interface(iface)
        address = str(identity(slot))
        group = "EMS-" + iface.upper()
        lines.extend([
            f"# {item['name']}: packets from {group} -> {iface} (source identity {address})",
            f"/ip/address/add address={address}/32 interface=br-ems comment=\"EMS {iface} SNAT identity\"",
            (f"/ip/firewall/mangle/add chain=prerouting src-address-list={group} "
             "dst-address-list=!EMS-BYPASS dst-address-type=!local "
             "action=mark-routing new-routing-mark=to-EMS passthrough=no "
             f"comment=\"EMS {iface} to single gateway\""),
            (f"/ip/firewall/nat/add chain=srcnat src-address-list={group} "
             f"out-interface=br-ems action=src-nat to-addresses={address} "
             f"comment=\"EMS {iface} source identity\""),
        ])
    lines.extend([
        "# Exclude these connections from FastTrack, or policy routing may be skipped.",
        "# Check with: /ip/firewall/connection/print and /ip/firewall/mangle/print stats",
        "# NOTE: no global masquerade on br-ems. Ensure return traffic and firewall.",
        "# Do NOT apply this script without reviewing existing routes, priority & LAN.",
    ])
    return "\n".join(lines) + "\n"
