"""Connection profiles, users and native Xray routing configuration.

Existing outbound IDs stay in proxy-profiles.sqlite3. No engine is started by
this module. WireGuard/OpenVPN profiles are saved for their own adapters.
"""
import json
import ipaddress
import re
import uuid
import proxy_profiles
import xray_runtime

PROTOCOLS = ("vless", "vmess", "wireguard", "ovpn")
XRAY = ("vless", "vmess")

def db(data):
    c = proxy_profiles.database(data)
    c.executescript("""
    CREATE TABLE IF NOT EXISTS connection_profiles (
      id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, protocol TEXT NOT NULL,
      listen TEXT NOT NULL, port INTEGER UNIQUE NOT NULL,
      transport TEXT NOT NULL, security TEXT NOT NULL, stream TEXT NOT NULL,
      network TEXT NOT NULL, output_id INTEGER REFERENCES profiles(id) ON DELETE SET NULL
    );
    CREATE TABLE IF NOT EXISTS connection_users (
      id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL,
      connection_id INTEGER NOT NULL REFERENCES connection_profiles(id) ON DELETE RESTRICT,
      uuid TEXT UNIQUE NOT NULL,
      output_id INTEGER REFERENCES profiles(id) ON DELETE SET NULL
    );
    """)
    return c

def name(value):
    v = str(value).strip()
    if not 1 <= len(v) <= 64:
        raise ValueError("نام باید بین ۱ تا ۶۴ کاراکتر باشد.")
    return v

def profiles(data):
    with db(data) as c:
        return [dict(r) for r in c.execute("SELECT id,name,protocol,listen,port,transport,security,network,output_id FROM connection_profiles ORDER BY id")]

def users(data):
    with db(data) as c:
        return [dict(r) for r in c.execute("""SELECT u.id,u.name,u.connection_id,
            u.output_id,p.name AS profile_name,p.protocol FROM connection_users u
            JOIN connection_profiles p ON p.id=u.connection_id ORDER BY u.id""")]

def profile_detail(data, id):
    with db(data) as c:
        r = c.execute("SELECT * FROM connection_profiles WHERE id=?", (id,)).fetchone()
        if r is None:
            raise LookupError("پروفایل یافت نشد.")
        return dict(r)

def user_detail(data, id):
    with db(data) as c:
        r = c.execute("SELECT * FROM connection_users WHERE id=?", (id,)).fetchone()
        if r is None:
            raise LookupError("کاربر یافت نشد.")
        return dict(r)

def save_profile(data, form, id=None):
    protocol = form.get("protocol")
    if protocol not in PROTOCOLS:
        raise ValueError("پروتکل نامعتبر.")
    port = int(form.get("port", 0))
    if not 1 <= port <= 65535:
        raise ValueError("پورت نامعتبر.")
    listen = str(ipaddress.ip_address(form.get("listen") or "127.0.0.1"))
    transport = form.get("transport", "tcp")
    security = form.get("security", "none")
    stream = {}
    network = ""
    if protocol in XRAY:
        if transport not in ("tcp", "ws", "grpc") or security not in ("none", "tls", "reality"):
            raise ValueError("Transport/Security نامعتبر.")
        if security == "reality" and (protocol != "vless" or transport != "tcp"):
            raise ValueError("در این نسخه REALITY فقط برای VLESS/TCP پذیرفته می‌شود.")
        stream = json.loads(form.get("stream") or "{}")
        if not isinstance(stream, dict) or set(stream) - {"wsSettings", "grpcSettings", "tlsSettings", "realitySettings", "tcpSettings"}:
            raise ValueError("فقط تنظیمات بومی streamSettings پذیرفته می‌شوند.")
        required = {"ws":"wsSettings","grpc":"grpcSettings"}.get(transport)
        if required and not isinstance(stream.get(required), dict):
            raise ValueError("تنظیمات Transport را وارد کنید.")
        if security != "none" and not isinstance(stream.get(security+"Settings"), dict):
            raise ValueError("تنظیمات TLS/REALITY الزامی است.")
    else:
        network = str(ipaddress.ip_network(form.get("network", ""), strict=True))
        transport = "udp" if protocol == "wireguard" else form.get("vpn_transport","udp")
        if transport not in ("tcp", "udp"):
            raise ValueError("Transport نامعتبر.")
        security = "native"
    row = (name(form["name"]), protocol, listen, port, transport, security,
           json.dumps(stream, ensure_ascii=False), network)
    with db(data) as c:
        if id is None:
            return c.execute("""INSERT INTO connection_profiles
                (name,protocol,listen,port,transport,security,stream,network)
                VALUES (?,?,?,?,?,?,?,?)""",row).lastrowid
        old = c.execute("SELECT protocol FROM connection_profiles WHERE id=?", (id,)).fetchone()
        if not old:
            raise LookupError("پروفایل یافت نشد.")
        if old["protocol"] != protocol and c.execute("SELECT 1 FROM connection_users WHERE connection_id=?", (id,)).fetchone():
            raise ValueError("پیش از تغییر پروتکل، کاربران وابسته را منتقل کنید.")
        c.execute("""UPDATE connection_profiles SET name=?,protocol=?,listen=?,port=?,
            transport=?,security=?,stream=?,network=? WHERE id=?""",(*row,id))
        return id

def save_user(data, form, id=None):
    profile_id = int(form["connection_id"])
    with db(data) as c:
        if not c.execute("SELECT 1 FROM connection_profiles WHERE id=?", (profile_id,)).fetchone():
            raise ValueError("پروفایل اتصال معتبر انتخاب کنید.")
        n = name(form["name"])
        if id is None:
            return c.execute("INSERT INTO connection_users(name,connection_id,uuid) VALUES(?,?,?)",
                             (n,profile_id,str(uuid.uuid4()))).lastrowid
        if not c.execute("UPDATE connection_users SET name=?,connection_id=? WHERE id=?", (n,profile_id,id)).rowcount:
            raise LookupError("کاربر یافت نشد.")
        return id

def assign_output(data, scope, id, output):
    if scope not in ("profile", "user"):
        raise ValueError("نوع مسیر نامعتبر.")
    table = "connection_profiles" if scope == "profile" else "connection_users"
    out = int(output) if output else None
    with db(data) as c:
        if out is not None and not c.execute("SELECT 1 FROM profiles WHERE id=?", (out,)).fetchone():
            raise ValueError("خروجی وجود ندارد.")
        if not c.execute(f"UPDATE {table} SET output_id=? WHERE id=?", (out,int(id))).rowcount:
            raise LookupError("ورودی وجود ندارد.")

def remove(data, scope, id):
    if scope not in ("profile", "user"):
        raise ValueError("نوع رکورد نامعتبر.")
    table = "connection_profiles" if scope == "profile" else "connection_users"
    with db(data) as c:
        c.execute(f"DELETE FROM {table} WHERE id=?", (int(id),))

def compile_xray(data):
    """Native config candidate; user rules precede inbound defaults.
    Default outbound is blackhole, so unmatched users cannot fall back to WAN.
    """
    with db(data) as c:
        ps = [dict(r) for r in c.execute("SELECT * FROM connection_profiles ORDER BY id")]
        us = [dict(r) for r in c.execute("SELECT * FROM connection_users ORDER BY id")]
        ids = {r["output_id"] for r in ps+us if r["output_id"] is not None}
        # Do not silently drop routes which belong to a different engine.
        for p in ps:
            if p["protocol"] not in XRAY and (p["output_id"] or any(u["connection_id"]==p["id"] and u["output_id"] for u in us)):
                raise ValueError("مسیر WireGuard/OpenVPN به Adapter مستقل نیاز دارد.")
        outbounds = [{"tag":"ems-block","protocol":"blackhole"}]
        for id in sorted(ids):
            outbounds.append(xray_runtime.make_outbound(proxy_profiles.detail(data,id)))
        inbound, user_rules, profile_rules = [], [], []
        for p in ps:
            if p["protocol"] not in XRAY:
                continue
            tag = f"ems-connection-{p['id']}"
            clients = []
            for u in us:
                if u["connection_id"] != p["id"]:
                    continue
                email = f"ems-user-{u['id']}@ems.invalid"
                clients.append({"id":u["uuid"],"email":email})
                if u["output_id"] is not None:
                    user_rules.append({"type":"field","inboundTag":[tag],"user":[email],
                                       "outboundTag":f"ems-out-{u['output_id']}"})
            if not clients:
                continue
            settings = {"clients":clients}
            if p["protocol"] == "vless":
                settings["decryption"] = "none"
            stream = json.loads(p["stream"])
            stream.update(network=p["transport"],security=p["security"])
            inbound.append({"tag":tag,"listen":p["listen"],"port":p["port"],
                            "protocol":p["protocol"],"settings":settings,"streamSettings":stream})
            if p["output_id"] is not None:
                profile_rules.append({"type":"field","inboundTag":[tag],
                                      "outboundTag":f"ems-out-{p['output_id']}"})
    if not inbound:
        raise ValueError("حداقل یک پروفایل Xray دارای کاربر بسازید.")
    return {"log":{"loglevel":"warning"},"inbounds":inbound,"outbounds":outbounds,
            "routing":{"domainStrategy":"AsIs","rules":user_rules+profile_rules},
            "stats":{},"policy":{"levels":{"0":{"statsUserUplink":True,"statsUserDownlink":True}},
                                 "system":{"statsOutboundUplink":True,"statsOutboundDownlink":True}}}
