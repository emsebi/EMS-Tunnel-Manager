"""Persistent proxy profiles and honest endpoint checks.

This is a management *draft store*, not an Xray/sing-box runtime. Raw links
and credentials are kept locally in /data with restrictive filesystem rights.
"""
import base64
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import time
from urllib.parse import urlsplit, parse_qs, unquote

PROTOCOLS = ("vless", "vmess", "trojan", "ss", "socks", "http", "custom")
ENGINES = ("xray", "sing-box", "paqet", "backhaul", "backpack", "custom")
TRANSPORTS = ("tcp", "ws", "grpc", "xhttp", "httpupgrade", "h2", "kcp", "quic", "other")
SECURITIES = ("none", "tls", "reality", "other")
MAX_RAW = 12000


def database(data):
    base = Path(data)
    base.mkdir(parents=True, exist_ok=True)
    file = base / "proxy-profiles.sqlite3"
    connection = sqlite3.connect(file, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        os.chmod(file, 0o600)
    except OSError:
        pass
    connection.execute("""CREATE TABLE IF NOT EXISTS profiles (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL, protocol TEXT NOT NULL, engine TEXT NOT NULL,
        address TEXT NOT NULL, port INTEGER NOT NULL, transport TEXT NOT NULL,
        security TEXT NOT NULL, sni TEXT NOT NULL, remark TEXT NOT NULL,
        raw TEXT NOT NULL, created INTEGER NOT NULL, updated INTEGER NOT NULL,
        ingress_label TEXT NOT NULL DEFAULT 'MikroTik VETH',
        output_label TEXT NOT NULL DEFAULT 'Not assigned'
    )""")
    existing = {row[1] for row in connection.execute("PRAGMA table_info(profiles)")}
    for key, default in (("ingress_label", "MikroTik VETH"), ("output_label", "Not assigned")):
        if key not in existing:
            connection.execute(f"ALTER TABLE profiles ADD COLUMN {key} TEXT NOT NULL DEFAULT '{default}'")
    connection.commit()
    return connection


def decode_b64(text):
    text = text.strip().replace("-", "+").replace("_", "/")
    data = base64.b64decode(text + "=" * (-len(text) % 4), validate=True)
    return data.decode("utf-8")


def parse_share(text):
    value = text.strip()
    if not value or len(value) > MAX_RAW:
        raise ValueError("Paste one share link or raw JSON (up to 12 KB).")
    if value.startswith("{"):
        obj = json.loads(value)
        if not isinstance(obj, dict):
            raise ValueError("JSON root must be an object.")
        if "outbounds" in obj or "outbound" in obj:
            return dict(protocol="custom", engine="xray", address="",
                        port=0, transport="other", security="other",
                        sni="", remark="Xray / sing-box raw JSON")
        if "add" in obj and "port" in obj:
            return vmess_object(obj)
        if "server" in obj and "server_port" in obj:
            return dict(protocol=str(obj.get("type","custom")).lower(),
                        engine="sing-box", address=str(obj["server"]),
                        port=int(obj["server_port"]), transport="other",
                        security="other", sni="", remark="Raw outbound")
        return dict(protocol="custom", engine="custom", address="", port=0,
                    transport="other", security="other", sni="", remark="Raw JSON")
    if value.startswith("vmess://"):
        payload = value[8:].split("#", 1)[0]
        try:
            return vmess_object(json.loads(decode_b64(payload)))
        except (ValueError, KeyError) as err:
            raise ValueError("Invalid VMess base64 JSON") from err
    parsed = urlsplit(value)
    protocol = parsed.scheme.lower()
    if protocol not in ("vless", "trojan", "ss", "socks", "http", "https"):
        raise ValueError("Supported links: vless:// vmess:// trojan:// ss:// socks:// http(s):// or raw JSON.")
    if protocol == "ss":
        # Shadowsocks base64 variants must be preserved; only URL host form is extracted.
        if not parsed.hostname:
            raise ValueError("SS link format not decoded; supply server fields manually.")
    if not parsed.hostname or not parsed.port:
        raise ValueError("Link does not contain a valid destination host and port.")
    query = parse_qs(parsed.query, keep_blank_values=True)
    first = lambda k, default="": query.get(k, [default])[0]
    name = unquote(parsed.fragment).strip() if parsed.fragment else ""
    sec = first("security", "none").lower()
    transport = first("type", "tcp").lower()
    return dict(protocol="http" if protocol == "https" else protocol,
                engine="xray" if protocol in ("vless", "trojan") else "sing-box",
                address=parsed.hostname, port=parsed.port,
                transport=transport if transport in TRANSPORTS else "other",
                security=sec if sec in SECURITIES else "other",
                sni=first("sni", first("serverName", first("host", ""))),
                remark=name)


def vmess_object(obj):
    if not isinstance(obj, dict):
        raise ValueError("VMess config must be an object.")
    sec = str(obj.get("tls", "none")).lower()
    transport = str(obj.get("net", "tcp")).lower()
    return dict(protocol="vmess", engine="xray", address=str(obj["add"]),
                port=int(obj["port"]),
                transport=transport if transport in TRANSPORTS else "other",
                security=sec if sec in SECURITIES else "other",
                sni=str(obj.get("sni") or obj.get("host") or ""),
                remark=str(obj.get("ps") or ""))


def validate_record(item):
    name = str(item.get("name", "")).strip()
    if not 1 <= len(name) <= 64:
        raise ValueError("Profile name must have 1–64 characters.")
    engine = str(item.get("engine", "xray")).lower()
    protocol = str(item.get("protocol", "custom")).lower()
    transport = str(item.get("transport", "tcp")).lower()
    security = str(item.get("security", "none")).lower()
    if engine not in ENGINES or protocol not in PROTOCOLS:
        raise ValueError("Unsupported core/protocol.")
    if transport not in TRANSPORTS or security not in SECURITIES:
        raise ValueError("Unsupported transport/security.")
    address = str(item.get("address", "")).strip()
    if not 1 <= len(address) <= 253 or not re.fullmatch(r"[a-zA-Z0-9.\-:\[\]]+", address):
        raise ValueError("Invalid server hostname / IP.")
    port = int(item.get("port", 0))
    if not 1 <= port <= 65535:
        raise ValueError("Destination port must be 1–65535.")
    raw = str(item.get("raw", "")).strip()
    if len(raw) > MAX_RAW:
        raise ValueError("Link/JSON too large.")
    if raw.startswith("{"):
        json.loads(raw)
    sni = str(item.get("sni", "")).strip()
    if len(sni) > 253:
        raise ValueError("SNI is too long.")
    remark = str(item.get("remark", "")).strip()
    ingress_label = str(item.get("ingress_label", "MikroTik VETH")).strip()[:80]
    output_label = str(item.get("output_label", "Not assigned")).strip()[:80]
    return dict(name=name, engine=engine, protocol=protocol, transport=transport,
                security=security, address=address, port=port, raw=raw, sni=sni,
                remark=remark[:256], ingress_label=ingress_label,
                output_label=output_label)


def save(data, item):
    fields = validate_record(item)
    now = int(time.time())
    with database(data) as db:
        cursor = db.execute("""INSERT INTO profiles
        (name,protocol,engine,address,port,transport,security,sni,remark,raw,ingress_label,output_label,created,updated)
        VALUES (:name,:protocol,:engine,:address,:port,:transport,:security,:sni,:remark,:raw,:ingress_label,:output_label,:created,:updated)""",
        dict(**fields, created=now, updated=now))
        return cursor.lastrowid



def update(data, profile_id, item):
    fields = validate_record(item)
    with database(data) as db:
        cursor = db.execute("""UPDATE profiles SET
        name=:name,protocol=:protocol,engine=:engine,address=:address,port=:port,
        transport=:transport,security=:security,sni=:sni,remark=:remark,raw=:raw,
        ingress_label=:ingress_label,output_label=:output_label,updated=:updated
        WHERE id=:id""", dict(**fields, updated=int(time.time()), id=int(profile_id)))
        if cursor.rowcount != 1:
            raise LookupError("Profile not found")
    return int(profile_id)


def listing(data):
    with database(data) as db:
        # Never put raw links with credentials in a list API.
        return [dict(row) for row in db.execute("""SELECT id,name,engine,protocol,address,
        port,transport,security,sni,remark,ingress_label,output_label,created,updated FROM profiles ORDER BY id DESC""")]


def detail(data, profile_id):
    with database(data) as db:
        row = db.execute("SELECT * FROM profiles WHERE id=?", (int(profile_id),)).fetchone()
    if row is None:
        raise LookupError("Profile not found")
    return dict(row)


def delete(data, profile_id):
    with database(data) as db:
        return db.execute("DELETE FROM profiles WHERE id=?", (int(profile_id),)).rowcount


def tcp_probe(host, port, timeout=3):
    """TCP socket reachability only. Does NOT validate proxy auth or tunnel."""
    started = time.monotonic()
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            ms = round((time.monotonic() - started) * 1000, 1)
            return {"reachable": True, "tcp_ms": ms, "scope": "TCP port only",
                    "notice": "No Xray/Reality handshake, tunnel, speed or external-IP test performed."}
    except (OSError, ValueError) as err:
        return {"reachable": False, "tcp_ms": None, "scope": "TCP port only",
                "notice": str(err)[:180]}
