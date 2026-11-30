"""Paqet KCP raw-TCP CLIENT profiles, as SOCKS5 outbounds for WG inbounds.

Design-only persistence: no raw sockets are opened and no process is launched.
Core is separately licensed MIT (hanselime/paqet). This code does not copy
proprietary behzadea12/Paqet-Panel code or assets.
"""
import ipaddress
import json
import re
import secrets
import sqlite3
import subprocess
import time

import proxy_profiles

HOST = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.-]{0,251}$")
IFACE = re.compile(r"^[A-Za-z0-9_.-]{1,30}$")
MAC = re.compile(r"^(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}$")
MODE = ("normal", "fast", "fast2", "fast3")
MAX_REFERENCE = 16000


def database(data):
    db = proxy_profiles.database(data)
    db.execute("""CREATE TABLE IF NOT EXISTS paqet_clients (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        remote_host TEXT NOT NULL,
        remote_port INTEGER NOT NULL,
        local_socks_port INTEGER NOT NULL UNIQUE,
        interface_name TEXT NOT NULL DEFAULT '',
        local_ip TEXT NOT NULL DEFAULT '',
        gateway_mac TEXT NOT NULL DEFAULT '',
        kcp_key TEXT NOT NULL,
        kcp_mode TEXT NOT NULL DEFAULT 'fast',
        connections INTEGER NOT NULL DEFAULT 1,
        server_reference TEXT NOT NULL DEFAULT '',
        output_profile_id INTEGER UNIQUE REFERENCES profiles(id) ON DELETE SET NULL,
        created INTEGER NOT NULL,
        updated INTEGER NOT NULL
    )""")
    db.commit()
    return db


def normalized(data, form, existing=None):
    existing = existing or {}
    name = str(form.get("name", "")).strip()
    if not name or len(name) > 64:
        raise ValueError("Name must have 1–64 characters.")
    host = str(form.get("remote_host", "")).strip()
    if not HOST.fullmatch(host) or ".." in host or host.endswith("."):
        raise ValueError("Provide the reachable remote server hostname / IPv4.")
    remote_port = int(form.get("remote_port", 0))
    socks_port = int(form.get("local_socks_port", 0))
    if not 1 <= remote_port <= 65535 or not 1024 <= socks_port <= 65535:
        raise ValueError("Invalid remote port or local SOCKS port (1024–65535).")
    mode = str(form.get("kcp_mode", "fast")).strip()
    if mode not in MODE:
        raise ValueError("Unsupported KCP mode.")
    connections = int(form.get("connections", 1))
    if not 1 <= connections <= 256:
        raise ValueError("Connections: 1–256.")
    iface = str(form.get("interface_name", "")).strip()
    local_ip = str(form.get("local_ip", "")).strip()
    mac = str(form.get("gateway_mac", "")).strip().lower()
    if iface and not IFACE.fullmatch(iface):
        raise ValueError("Invalid local network interface.")
    if local_ip:
        local_ip = str(ipaddress.IPv4Address(local_ip))
    if mac and not MAC.fullmatch(mac):
        raise ValueError("Invalid gateway MAC address.")
    key = str(form.get("kcp_key", "")).strip()
    if not key and existing:
        key = existing["kcp_key"]
    if not key:
        key = secrets.token_urlsafe(26)
    if len(key) > 256 or any(c in key for c in "\x00\r\n"):
        raise ValueError("KCP key is too long or contains invalid characters.")
    ref = str(form.get("server_reference","")).strip()
    if len(ref) > MAX_REFERENCE:
        raise ValueError("Remote configuration reference is limited to 16 KB.")
    return dict(name=name,remote_host=host,remote_port=remote_port,
                local_socks_port=socks_port,interface_name=iface,
                local_ip=local_ip,gateway_mac=mac,kcp_key=key,
                kcp_mode=mode,connections=connections,server_reference=ref)


def proxy_values(record):
    # This profile is a SOCKS5 endpoint offered BY paqet client (once running).
    return dict(name="Paqet · "+record["name"], protocol="socks",
                engine="paqet", address="127.0.0.1",
                port=record["local_socks_port"], transport="tcp",
                security="none", sni="", raw="", remark="Paqet raw-TCP client; engine not running",
                ingress_label="WireGuard from MikroTik",
                output_label="Paqet / "+record["name"])


def create(data, form):
    record = normalized(data, form)
    now = int(time.time())
    with database(data) as db:
        profile = proxy_profiles.validate_record(proxy_values(record))
        p = db.execute("""INSERT INTO profiles
        (name,protocol,engine,address,port,transport,security,sni,remark,raw,
         ingress_label,output_label,created,updated)
        VALUES (:name,:protocol,:engine,:address,:port,:transport,:security,
         :sni,:remark,:raw,:ingress_label,:output_label,:created,:updated)""",
         dict(**profile,created=now,updated=now)).lastrowid
        entry = db.execute("""INSERT INTO paqet_clients
        (name,remote_host,remote_port,local_socks_port,interface_name,local_ip,
         gateway_mac,kcp_key,kcp_mode,connections,server_reference,
         output_profile_id,created,updated)
        VALUES (:name,:remote_host,:remote_port,:local_socks_port,:interface_name,
         :local_ip,:gateway_mac,:kcp_key,:kcp_mode,:connections,:server_reference,
         :output_profile_id,:created,:updated)""",
         dict(**record,output_profile_id=p,created=now,updated=now)).lastrowid
        return entry


def listing(data):
    with database(data) as db:
        return [dict(row) for row in db.execute("""SELECT id,name,remote_host,
         remote_port,local_socks_port,interface_name,local_ip,gateway_mac,
         kcp_mode,connections,output_profile_id,created,updated
         FROM paqet_clients ORDER BY id DESC""")]


def detail(data,id):
    with database(data) as db:
        row=db.execute("SELECT * FROM paqet_clients WHERE id=?",(int(id),)).fetchone()
        if row is None:
            raise LookupError("Paqet client not found")
        return dict(row)


def update(data,id,form):
    old=detail(data,id)
    record=normalized(data,form,old)
    now=int(time.time())
    with database(data) as db:
        cur=db.execute("""UPDATE paqet_clients SET
         name=:name,remote_host=:remote_host,remote_port=:remote_port,
         local_socks_port=:local_socks_port,interface_name=:interface_name,
         local_ip=:local_ip,gateway_mac=:gateway_mac,kcp_key=:kcp_key,
         kcp_mode=:kcp_mode,connections=:connections,
         server_reference=:server_reference,updated=:updated
         WHERE id=:id""",dict(**record,updated=now,id=int(id)))
        if not cur.rowcount:
            raise LookupError("Paqet client not found")
        profile = proxy_profiles.validate_record(proxy_values(record))
        db.execute("""UPDATE profiles SET
         name=:name,protocol=:protocol,engine=:engine,address=:address,
         port=:port,transport=:transport,security=:security,sni=:sni,
         remark=:remark,raw=:raw,ingress_label=:ingress_label,
         output_label=:output_label,updated=:updated
         WHERE id=:id""",dict(**profile,updated=now,id=old["output_profile_id"]))
    return id


def delete(data,id):
    with database(data) as db:
        row=db.execute("SELECT output_profile_id FROM paqet_clients WHERE id=?",(int(id),)).fetchone()
        if row is None:
            return 0
        db.execute("DELETE FROM paqet_clients WHERE id=?",(int(id),))
        # Existing mappings remain but become unassigned via FK ON DELETE SET NULL.
        if row["output_profile_id"] is not None:
            db.execute("DELETE FROM profiles WHERE id=?",(row["output_profile_id"],))
        return 1


def client_yaml(data,id):
    profile=detail(data,id)
    if not all(profile[x] for x in ("interface_name","local_ip","gateway_mac")):
        raise ValueError("Local NIC, IP and gateway MAC are needed to export a runnable client YAML.")
    q=lambda value:json.dumps(str(value),ensure_ascii=False)
    return (
        'role: "client"\nlog:\n  level: "info"\nsocks5:\n'
        f'  - listen: "127.0.0.1:{profile["local_socks_port"]}"\n'
        'network:\n'
        f'  interface: {q(profile["interface_name"])}\n'
        '  ipv4:\n'
        f'    addr: {q(profile["local_ip"] + ":0")}\n'
        f'    router_mac: {q(profile["gateway_mac"])}\n'
        'server:\n'
        f'  addr: {q(profile["remote_host"] + ":" + str(profile["remote_port"]))}\n'
        'transport:\n  protocol: "kcp"\n'
        f'  conn: {profile["connections"]}\n'
        f'  kcp:\n    mode: {q(profile["kcp_mode"])}\n'
        '    block: "aes"\n'
        f'    key: {q(profile["kcp_key"])}\n'
    )


def server_reference(data,id):
    return detail(data,id)["server_reference"]


def detect_local_network():
    """Read-only best-effort inspection of the container namespace.

    Does not open a TCP/UDP connection or alter routes/firewall. The visible
    interface may be a Docker bridge/VETH and can be unsuitable for raw PCAP.
    """
    result = {"interface_name": "", "local_ip": "", "gateway_mac": ""}
    try:
        proc = subprocess.run(["ip", "-4", "route", "get", "1.1.1.1"],
                              capture_output=True, text=True, timeout=3, check=True)
        text = proc.stdout
        m_dev = re.search(r"\bdev\s+(\S+)", text)
        m_src = re.search(r"\bsrc\s+(\d{1,3}(?:\.\d{1,3}){3})", text)
        m_gw = re.search(r"\bvia\s+(\d{1,3}(?:\.\d{1,3}){3})", text)
        if m_dev and IFACE.fullmatch(m_dev.group(1)):
            result["interface_name"] = m_dev.group(1)
        if m_src:
            result["local_ip"] = str(ipaddress.IPv4Address(m_src.group(1)))
        if m_gw and result["interface_name"]:
            proc = subprocess.run(["ip", "neigh", "show", "to", m_gw.group(1),
                                   "dev", result["interface_name"]],
                                  capture_output=True,text=True,timeout=3,check=True)
            m_mac=re.search(r"\blladdr\s+((?:[0-9a-f]{2}:){5}[0-9a-f]{2})\b",
                            proc.stdout, re.IGNORECASE)
            if m_mac:
                result["gateway_mac"] = m_mac.group(1).lower()
    except (OSError,ValueError,subprocess.SubprocessError):
        pass
    return result


def import_server_reference(reference):
    """Extract a few documented Paqet SERVER-YAML scalars only.

    Do not execute YAML or overwrite user-entered remote host with a private
    network.ipv4.addr. This is a conservative import helper, not a YAML loader.
    """
    if not reference or len(reference) > MAX_REFERENCE:
        raise ValueError("Paste a Paqet server YAML (up to 16 KB).")
    result={}
    stack=[]
    for line in reference.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match=re.match(r"^(\s*)([a-z_]+):(?:\s*(.*))?$",line)
        if not match:
            continue
        indent=len(match.group(1).expandtabs(2))
        key=match.group(2)
        value=(match.group(3) or "").strip()
        while stack and stack[-1][0] >= indent:
            stack.pop()
        path=tuple([node[1] for node in stack]+[key])
        if not value:
            stack.append((indent,key))
            continue
        if value.startswith('"'):
            try:
                value=json.loads(value)
            except ValueError:
                continue
        elif value.startswith("'") and value.endswith("'"):
            value=value[1:-1]
        else:
            value=value.split(" #",1)[0].strip()
        value=str(value)
        if path==("role",) and value.lower()!="server":
            raise ValueError("Expected role: server; do not import a client config here.")
        if path==("listen","addr"):
            match_port=re.fullmatch(r"(?:\[[^\]]+\]|[^:]*):(\d{1,5})",value)
            if match_port and 1 <= int(match_port.group(1)) <= 65535:
                result["remote_port"]=match_port.group(1)
        elif path==("network","ipv4","addr"):
            pair=re.fullmatch(r"(\d{1,3}(?:\.\d{1,3}){3}):(\d{1,5})",value)
            if pair:
                try:
                    ip=ipaddress.IPv4Address(pair.group(1))
                    if ip.is_global:
                        result["remote_host"]=str(ip)
                except ipaddress.AddressValueError:
                    pass
        elif path==("transport","kcp","key") and value:
            result["kcp_key"]=value
        elif path==("transport","kcp","mode") and value in MODE:
            result["kcp_mode"]=value
        elif path==("transport","conn"):
            try:
                n=int(value)
                if 1 <= n <= 256:
                    result["connections"]=str(n)
            except ValueError:
                pass
    if not any(k in result for k in ("remote_port","kcp_key","remote_host")):
        raise ValueError("No compatible Paqet server listen/port/KCP fields found.")
    return result
