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
            "table", str(table))
    if not rule_exists(address, table, priority):
        command("ip", "-4", "rule", "add", "from", str(address) + "/32",
                "table", str(table), "priority", str(priority))
    return {"source":str(address), "table": table, "priority": priority}


def activate(iface):
    info = ensure_fail_closed(iface)
    command("ip", "-4", "route", "replace", "default", "dev", iface,
            "table", str(info["table"]))
    return info


def deactivate(iface):
    """Never allow traffic to fall back to the normal WAN default route."""
    info = ensure_fail_closed(iface)
    return info


def routing_preview(iface):
    slot = slot_from_interface(iface)
    return {"interface":iface, "identity":str(identity(slot)),
            "table":BASE_TABLE + slot, "gateway":"10.250.0.2",
            "router_bridge":"10.250.0.1",
            "note":"MikroTik chooses users; SNAT only selected flows to this identity."}
