"""WireGuard INBOUND definitions: MikroTik -> Xray/sing-box -> selected outbound.

The previous WireGuard lab egress is kept isolated. This new draft store never
starts a VPN interface or modifies RouterOS. Interface keys are sensitive and
must only be exported by authorized admin. No real handshake status is inferred.
"""
import base64
import ipaddress
import re
import sqlite3
import subprocess
import time

import proxy_profiles

HOST = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.-]{0,251}$")
NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,30}$")


def database(data):
    db = proxy_profiles.database(data)
    db.execute("""CREATE TABLE IF NOT EXISTS wg_inbounds (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        listen_port INTEGER NOT NULL UNIQUE,
        endpoint_host TEXT NOT NULL,
        server_address TEXT NOT NULL,
        client_address TEXT NOT NULL,
        server_private TEXT NOT NULL,
        server_public TEXT NOT NULL,
        client_private TEXT NOT NULL,
        client_public TEXT NOT NULL,
        outbound_profile_id INTEGER REFERENCES profiles(id) ON DELETE SET NULL,
        enabled INTEGER NOT NULL DEFAULT 0,
        note TEXT NOT NULL DEFAULT '',
        created INTEGER NOT NULL,
        updated INTEGER NOT NULL
    )""")
    db.commit()
    return db


def keys():
    priv = subprocess.run(["wg","genkey"],check=True,capture_output=True,
                          text=True,timeout=8).stdout.strip()
    pub = subprocess.run(["wg","pubkey"],input=priv+"\n",check=True,
                         capture_output=True,text=True,timeout=8).stdout.strip()
    for item in (priv,pub):
        if len(base64.b64decode(item, validate=True)) != 32:
            raise ValueError("Invalid generated WireGuard key")
    return priv,pub


def fields(data, payload):
    name = str(payload.get("name","")).strip()
    if not NAME.fullmatch(name):
        raise ValueError("Name: 1–31 Latin letters, digits, _ or -, beginning with a letter.")
    port = int(payload.get("listen_port",0))
    if port < 1 or port > 65535:
        raise ValueError("UDP port must be 1–65535.")
    host = str(payload.get("endpoint_host","")).strip()
    if not HOST.fullmatch(host) or ".." in host or host.endswith("."):
        raise ValueError("Invalid address reachable by MikroTik.")
    server = ipaddress.IPv4Interface(payload.get("server_address",""))
    client = ipaddress.IPv4Interface(payload.get("client_address",""))
    if server.network.prefixlen > 30 or client.ip not in server.network:
        raise ValueError("Server and client must be in same /30 or larger subnet.")
    if server.ip in (server.network.network_address,server.network.broadcast_address) or server.ip == client.ip or client.ip in (server.network.network_address,server.network.broadcast_address):
        raise ValueError("Server and client tunnel IP must differ and be usable.")
    raw_out = str(payload.get("outbound_profile_id","")).strip()
    out = None if not raw_out else int(raw_out)
    if out is not None:
        proxy_profiles.detail(data,out)
    enabled = 1 if str(payload.get("enabled","")).lower() in ("1","true","on","yes") else 0
    return {"name":name, "listen_port":port, "endpoint_host":host,
            "server_address":str(server), "client_address":str(client),
            "outbound_profile_id":out, "enabled":enabled,
            "note":str(payload.get("note","")).strip()[:256]}


def create(data, payload):
    info=fields(data,payload)
    server_private,server_public=keys()
    client_private,client_public=keys()
    stamp=int(time.time())
    with database(data) as db:
        cursor=db.execute("""INSERT INTO wg_inbounds
            (name,listen_port,endpoint_host,server_address,client_address,
             server_private,server_public,client_private,client_public,
             outbound_profile_id,enabled,note,created,updated)
            VALUES (:name,:listen_port,:endpoint_host,:server_address,:client_address,
                    :server_private,:server_public,:client_private,:client_public,
                    :outbound_profile_id,:enabled,:note,:created,:updated)""",
            dict(**info,server_private=server_private,server_public=server_public,
                 client_private=client_private,client_public=client_public,
                 created=stamp,updated=stamp))
    return cursor.lastrowid


def listing(data):
    with database(data) as db:
        return [dict(row) for row in db.execute("""SELECT w.id,w.name,w.listen_port,
            w.endpoint_host,w.server_address,w.client_address,
            w.outbound_profile_id,w.enabled,w.note,w.created,w.updated,
            p.name AS outbound_name,p.protocol AS outbound_protocol,
            p.engine AS outbound_engine
            FROM wg_inbounds w LEFT JOIN profiles p ON w.outbound_profile_id=p.id
            ORDER BY w.id""")]


def detail(data,id):
    with database(data) as db:
        row=db.execute("SELECT * FROM wg_inbounds WHERE id=?",(int(id),)).fetchone()
        if row is None:
            raise LookupError("Inbound not found")
        return dict(row)


def update(data,id,payload):
    info=fields(data,payload)
    with database(data) as db:
        cur=db.execute("""UPDATE wg_inbounds SET name=:name,listen_port=:listen_port,
           endpoint_host=:endpoint_host,server_address=:server_address,
           client_address=:client_address,outbound_profile_id=:outbound_profile_id,
           enabled=:enabled,note=:note,updated=:updated WHERE id=:id""",
           dict(**info,id=int(id),updated=int(time.time())))
        if cur.rowcount != 1:
            raise LookupError("Inbound not found")
    return id


def delete(data,id):
    with database(data) as db:
        return db.execute("DELETE FROM wg_inbounds WHERE id=?",(int(id),)).rowcount


def routeros_script(data,id):
    """Client import DRAFT for RouterOS 7; private key inside, admin only.

    Deliberately never installs default routes, mangle, user policy or masquerade.
    """
    t=detail(data,id)
    ifname="ems-wg"+str(t["id"])
    client_ip=ipaddress.IPv4Interface(t["client_address"])
    return (
        "# EMS Tunnel Manager: WireGuard inbound client for MikroTik RouterOS 7\n"
        "# CAUTION: contains client private key; transfer securely.\n"
        "# REVIEW before importing. No automatic default route or mangle is added.\n"
        f"/interface/wireguard/add name={ifname} private-key=\"{t['client_private']}\" "
        f"comment=\"EMS inbound {t['name']}\"\n"
        f"/ip/address/add interface={ifname} address={client_ip}\n"
        f"/interface/wireguard/peers/add interface={ifname} "
        f"public-key=\"{t['server_public']}\" "
        f"endpoint-address={t['endpoint_host']} endpoint-port={t['listen_port']} "
        "allowed-address=0.0.0.0/0 persistent-keepalive=25s\n"
        "# Add route/firewall policy on RouterOS separately after core tests.\n"
    )


def routing_preview(data,id):
    t=detail(data,id)
    outbound="Unassigned"
    if t["outbound_profile_id"] is not None:
        try:
            outbound=proxy_profiles.detail(data,t["outbound_profile_id"])["name"]
        except LookupError:
            pass
    return {"inbound_tag":f"wg-in-{t['id']}",
            "outbound_profile_id":t["outbound_profile_id"],
            "outbound":outbound,
            "active":False,
            "notice":"Saved draft. Engine ingress/routing is NOT running."}


def bind_output(data, inbound_id, profile_id):
    """Assign a WireGuard inbound to one logical proxy outbound."""
    if profile_id is not None:
        proxy_profiles.detail(data,int(profile_id))
    with database(data) as db:
        result=db.execute("UPDATE wg_inbounds SET outbound_profile_id=?,updated=? WHERE id=?",
              (profile_id,int(time.time()),int(inbound_id)))
        if result.rowcount!=1:
            raise LookupError("WireGuard inbound not found")
