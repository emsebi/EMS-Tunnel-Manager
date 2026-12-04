"""Save explicit two-endpoint native configuration files, never run them here.

JSON is valid YAML for Paqet. Backhaul uses the upstream server/client TOML
schema. No firewall, routing, SSH or service changes are performed.
"""
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import uuid

KINDS = ("paqet","backhaul")
ID = re.compile(r"[a-f0-9]{32}")
NIC = re.compile(r"[A-Za-z0-9_.-]{1,32}")
MAC = re.compile(r"(?:[a-fA-F0-9]{2}:){5}[a-fA-F0-9]{2}")

def port(v):
    n=int(v)
    if not 1 <= n <= 65535:
        raise ValueError("پورت نامعتبر")
    return n

def ip(v):
    return str(ipaddress.IPv4Address(v))

def host(v):
    v=str(v).strip()
    if not re.fullmatch(r"[a-zA-Z0-9.-]{1,253}",v):
        raise ValueError("آدرس سرور نامعتبر")
    return v

def endpoint(v):
    h,p=v.rsplit(":",1)
    return f"{host(h)}:{port(p)}"

def forward_rows(v):
    """One local-port=target-host:target-port per line, optional /udp."""
    result=[]
    for line in v.splitlines():
        if not line.strip():
            continue
        a,b=line.strip().split("=",1)
        dst,sep,proto=b.partition("/")
        proto=proto if sep else "tcp"
        if proto not in ("tcp","udp"):
            raise ValueError("پروتکل Forward نامعتبر")
        result.append({"listen":f"127.0.0.1:{port(a)}",
                       "target":endpoint(dst),"protocol":proto})
    if len(result)>64 or len({(x["listen"],x["protocol"]) for x in result})!=len(result):
        raise ValueError("پورت تکراری یا تعداد Forward بیش از حد")
    return result

def render(form):
    kind=form.get("kind")
    if kind not in KINDS:
        raise ValueError("موتور نامعتبر")
    reachable=f"{host(form['server_host'])}:{port(form['server_port'])}"
    bind=f"{ip(form['server_ip'])}:{port(form['server_port'])}"
    token=str(form.get("token","")).strip()
    if not 12 <= len(token)<=128 or not re.fullmatch(r"[ -~]+",token):
        raise ValueError("کلید مشترک بین ۱۲ تا ۱۲۸ کاراکتر ASCII")
    rows=forward_rows(form.get("forwards",""))
    if kind=="paqet":
        def network(side,p):
            nic=form[f"{side}_nic"].strip()
            mac=form[f"{side}_mac"].strip()
            if not NIC.fullmatch(nic) or not MAC.fullmatch(mac):
                raise ValueError("نام کارت شبکه یا MAC گیت‌وی نامعتبر")
            return {"interface":nic,"ipv4":{"addr":f"{ip(form[side+'_ip'])}:{p}","router_mac":mac}}
        con=int(form.get("connections","1"))
        mode=form.get("mode","fast")
        if not 1<=con<=256 or mode not in ("normal","fast","fast2","fast3"):
            raise ValueError("پارامتر KCP نامعتبر")
        common={"log":{"level":"info"},"transport":{"protocol":"kcp","conn":con,
                     "kcp":{"mode":mode,"block":"aes","key":token}}}
        client=dict(common,role="client",network=network("client",0),server={"addr":reachable})
        server=dict(common,role="server",network=network("server",port(form["server_port"])),
                    listen={"addr":f":{port(form['server_port'])}"})
        socks=form.get("socks_port","").strip()
        if socks:
            client["socks5"]=[{"listen":f"127.0.0.1:{port(socks)}"}]
        if rows:
            if socks and any(x["listen"]==client["socks5"][0]["listen"] and x["protocol"]=="tcp" for x in rows):
                raise ValueError("پورت SOCKS و Forward تکراری است")
            client["forward"]=rows
        if not socks and not rows:
            raise ValueError("SOCKS یا Forward تعریف کنید")
        return {"client.yaml":json.dumps(client,indent=2),"server.yaml":json.dumps(server,indent=2)}
    transport=form.get("backhaul_transport","tcp")
    if transport not in ("tcp","tcpmux","ws","wsmux","udp"):
        raise ValueError("Transport پشتیبانی‌نشده در این Adapter")
    if not rows:
        raise ValueError("حداقل یک Port Forward لازم است")
    if any(x["protocol"]!="tcp" for x in rows):
        raise ValueError("در این Adapter فقط Forward TCP تولید می‌شود")
    q=json.dumps
    forwards=[x["listen"]+"="+x["target"] for x in rows]
    def common():
        return f"transport = {q(transport)}\ntoken = {q(token)}\nlog_level = \"info\"\n"
    return {
        "server.toml":"[server]\n"+f"bind_addr = {q(bind)}\n"+common()+"sniffer = false\nports = "+q(forwards)+"\n",
        "client.toml":"[client]\n"+f"remote_addr = {q(reachable)}\n"+common()+"connection_pool = 8\nsniffer = false\n"
    }

def create(data, form):
    name=str(form.get("name","")).strip()
    if not 1<=len(name)<=64:
        raise ValueError("نام تانل نامعتبر")
    configs=render(form)
    root=Path(data)/"native-transports"
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    id=uuid.uuid4().hex
    stage=Path(tempfile.mkdtemp(prefix=".candidate-",dir=root))
    try:
        for filename,content in configs.items():
            f=stage/filename
            f.write_text(content+"\n",encoding="utf-8")
            f.chmod(0o600)
        meta=stage/"manifest.json"
        meta.write_text(json.dumps({"id":id,"name":name,"kind":form["kind"],"files":list(configs)},ensure_ascii=False))
        meta.chmod(0o600)
        stage.rename(root/id)
    except Exception:
        shutil.rmtree(stage,ignore_errors=True)
        raise
    return id

def listing(data):
    root=Path(data)/"native-transports"
    if not root.exists():
        return []
    result=[]
    for p in sorted(root.iterdir()):
        if ID.fullmatch(p.name) and (p/"manifest.json").is_file():
            result.append(json.loads((p/"manifest.json").read_text()))
    return result

def file_path(data,id,filename):
    if not ID.fullmatch(id) or filename not in ("client.yaml","server.yaml","client.toml","server.toml"):
        raise LookupError("فایل نامعتبر")
    p=Path(data)/"native-transports"/id/filename
    if not p.is_file():
        raise LookupError("فایل وجود ندارد")
    return p
