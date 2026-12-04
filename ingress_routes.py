"""Persist input identity -> selected outbound PROFILE drafts.

RouterOS can identify traffic using SNAT/DSCP/Address Lists; this module DOES
NOT configure or enforce network dataplane rules. Several inputs can share
one outbound. Exactly one destination per input identifier.
"""
import ipaddress
import re
import sqlite3
import time
import proxy_profiles

MARKERS = {
    "snat_ip": "Source NAT IP (SNAT)",
    "dscp": "DSCP (0–63)",
    "address_list": "MikroTik Address List (name)",
    "source_cidr": "Source CIDR",
    "routing_mark": "RouterOS Routing Mark (name)",
    "interface": "Input interface / VETH",
    "vlan": "VLAN ID",
    "tcp_port": "TCP listener port",
    "udp_port": "UDP listener port",
    "custom": "Custom tag",
}
ROUTER_ONLY = {"address_list", "routing_mark", "vlan"}
VALID_NAME = re.compile(r"^[A-Za-z0-9_.:@-]{1,80}$")


def database(data):
    db = proxy_profiles.database(data)
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("""CREATE TABLE IF NOT EXISTS ingress_routes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        marker_type TEXT NOT NULL,
        marker_value TEXT NOT NULL,
        profile_id INTEGER REFERENCES profiles(id) ON DELETE SET NULL,
        enabled INTEGER NOT NULL DEFAULT 1,
        note TEXT NOT NULL DEFAULT '',
        created INTEGER NOT NULL,
        updated INTEGER NOT NULL,
        UNIQUE(marker_type, marker_value)
    )""")
    db.commit()
    return db


def normalized(data, item):
    name = str(item.get("name", "")).strip()
    if not 1 <= len(name) <= 64:
        raise ValueError("Input name must have 1–64 characters.")
    marker_type = str(item.get("marker_type", "")).strip()
    if marker_type not in MARKERS:
        raise ValueError("Choose a supported input identifier.")
    value = str(item.get("marker_value", "")).strip()
    if marker_type == "snat_ip":
        value = str(ipaddress.IPv4Address(value))
    elif marker_type == "source_cidr":
        value = str(ipaddress.IPv4Network(value, strict=False))
    elif marker_type == "dscp":
        num = int(value)
        if num < 0 or num > 63:
            raise ValueError("DSCP must be 0–63.")
        value = str(num)
    elif marker_type == "vlan":
        num = int(value)
        if num < 1 or num > 4094:
            raise ValueError("VLAN ID must be 1–4094.")
        value = str(num)
    elif marker_type in ("tcp_port", "udp_port"):
        num = int(value)
        if num < 1 or num > 65535:
            raise ValueError("Port must be 1–65535.")
        value = str(num)
    elif not VALID_NAME.fullmatch(value):
        raise ValueError("Identifier: 1–80 letters/digits/_.:@- only.")
    raw_id = str(item.get("profile_id", "")).strip()
    if not raw_id:
        profile_id = None
    else:
        profile_id = int(raw_id)
        if profile_id <= 0:
            raise ValueError("Invalid output profile.")
        proxy_profiles.detail(data, profile_id)
    enabled = 1 if str(item.get("enabled", "")).lower() in ("1","on","yes","true") else 0
    note = str(item.get("note", "")).strip()[:256]
    return dict(name=name, marker_type=marker_type, marker_value=value,
                profile_id=profile_id, enabled=enabled, note=note)


def add(data, item):
    record = normalized(data, item)
    now = int(time.time())
    with database(data) as db:
        cursor = db.execute("""INSERT INTO ingress_routes
            (name,marker_type,marker_value,profile_id,enabled,note,created,updated)
            VALUES (:name,:marker_type,:marker_value,:profile_id,:enabled,:note,:created,:updated)""",
            dict(**record,created=now,updated=now))
        return cursor.lastrowid


def update(data, route_id, item):
    record = normalized(data, item)
    with database(data) as db:
        cur = db.execute("""UPDATE ingress_routes SET name=:name,marker_type=:marker_type,
            marker_value=:marker_value,profile_id=:profile_id,enabled=:enabled,
            note=:note,updated=:updated WHERE id=:id""",
            dict(**record,updated=int(time.time()),id=int(route_id)))
        if not cur.rowcount:
            raise LookupError("Input identifier not found.")
    return int(route_id)


def listing(data):
    with database(data) as db:
        rows = db.execute("""SELECT r.id,r.name,r.marker_type,r.marker_value,
             r.profile_id,r.enabled,r.note,r.created,r.updated,
             p.name AS output_name,p.protocol AS output_protocol,
             p.engine AS output_engine
             FROM ingress_routes AS r
             LEFT JOIN profiles AS p ON p.id = r.profile_id
             ORDER BY r.name COLLATE NOCASE,r.id""")
        return [dict(row) for row in rows]


def detail(data, route_id):
    with database(data) as db:
        row = db.execute("SELECT * FROM ingress_routes WHERE id=?",(int(route_id),)).fetchone()
        if row is None:
            raise LookupError("Input not found")
        return dict(row)


def delete(data, route_id):
    with database(data) as db:
        return db.execute("DELETE FROM ingress_routes WHERE id=?",(int(route_id),)).rowcount


def bind_output(data, route_id, profile_id):
    """Only change one saved mapping; leave input identity intact."""
    if profile_id is not None:
        proxy_profiles.detail(data,int(profile_id))
    with database(data) as db:
        result=db.execute("UPDATE ingress_routes SET profile_id=?,updated=? WHERE id=?",
              (profile_id,int(time.time()),int(route_id)))
        if result.rowcount!=1:
            raise LookupError("Input identity not found")
