"""Minimal real Xray client runtime: selected stored outbound profiles -> local SOCKS listeners.

Scope: VLESS/VMess share links (TCP, WebSocket, gRPC), TLS/REALITY, and
Paqet's local SOCKS5 endpoint. No NAT gateway, TUN, WireGuard client or
raw PCAP is claimed to be implemented here. Unlike the legacy draft storage
this module starts a REAL Xray-core subprocess after Xray -test succeeds.
"""
import ipaddress
import json
import os
from pathlib import Path
import signal
import subprocess
import threading
import time
from urllib.parse import parse_qs, unquote, urlsplit
import uuid
import proxy_profiles

_LOCK = threading.RLock()
_PROCESS = None
_LOG = None
_CONFIG = None
_LAST = "Not started"
BIN = os.environ.get("EMS_XRAY_BIN", "/usr/local/bin/xray")
MIN_PORT, MAX_PORT = 12000, 20000


def listener_port(profile_id):
    num = int(profile_id)
    port = MIN_PORT + num
    if port > MAX_PORT or port < MIN_PORT + 1:
        raise ValueError("Profile ID exceeds Xray local listener range.")
    return port


def opts(url):
    q = parse_qs(url.query, keep_blank_values=True)
    return lambda key, default="": q.get(key, [default])[0]


def stream_for(proto, network, security, options, fallback_sni):
    if network not in ("tcp", "ws", "grpc"):
        raise ValueError("Xray runtime currently supports TCP, WS or gRPC; leave other transports as drafts.")
    settings = {"network": network}
    if network == "ws":
        settings["wsSettings"] = {
            "path": unquote(options("path", "/")),
            "headers": {"Host": options("host")} if options("host") else {}
        }
    if network == "grpc":
        settings["grpcSettings"] = {"serviceName": options("serviceName")}
    if security == "reality":
        public_key = options("pbk")
        servername = options("sni", fallback_sni)
        if not public_key or not servername:
            raise ValueError("REALITY requires public key (pbk) and SNI.")
        settings["security"] = "reality"
        settings["realitySettings"] = {
            "show": False,
            "serverName": servername,
            "fingerprint": options("fp", "chrome"),
            "publicKey": public_key,
            "shortId": options("sid")
        }
        spider = options("spx")
        if spider:
            settings["realitySettings"]["spiderX"] = unquote(spider)
    elif security == "tls":
        settings["security"] = "tls"
        settings["tlsSettings"] = {"serverName": options("sni", fallback_sni)}
    elif security not in ("none", ""):
        raise ValueError("Unsupported Xray security.")
    return settings


def make_outbound(profile):
    pid = profile["id"]
    engine = profile["engine"]
    tag = f"ems-out-{pid}"
    if engine == "paqet" and profile["protocol"] == "socks":
        if profile["address"] != "127.0.0.1":
            raise ValueError("Managed Paqet must use localhost SOCKS5.")
        return {"tag": tag, "protocol": "socks", "settings": {
            "servers": [{"address": "127.0.0.1", "port": int(profile["port"])}]}}
    if engine != "xray":
        raise ValueError("Only Xray managed VLESS/VMess and Paqet SOCKS5 outputs can run.")
    raw = profile["raw"]
    if not raw or not raw.startswith(("vless://", "vmess://")):
        raise ValueError("Xray runtime requires complete VLESS/VMess share link, not just host fields.")
    scheme = raw.split("://",1)[0]
    parsed = proxy_profiles.parse_share(raw)
    address = profile.get("address") or parsed["address"]
    port = int(profile.get("port") or parsed["port"])
    server_name = profile.get("sni") or parsed.get("sni") or parsed["address"]
    if not (1 <= port <= 65535):
        raise ValueError("Invalid foreign server port.")
    if scheme == "vless":
        link = urlsplit(raw)
        try:
            user_id = str(uuid.UUID(unquote(link.username or "")))
        except (ValueError, TypeError):
            raise ValueError("VLESS share link requires a UUID.")
        raw_opts = opts(link)
        def o(key, default=""):
            return server_name if key == "sni" else raw_opts(key, default)
        user = {"id": user_id, "encryption": "none"}
        if o("flow"):
            user["flow"] = o("flow")
        outbound = {"tag": tag, "protocol": "vless", "settings": {
            "vnext": [{"address": address, "port": port, "users": [user]}]}}
        outbound["streamSettings"] = stream_for("vless",
             parsed["transport"], parsed["security"], o, server_name)
        return outbound
    # vmess:// base64 JSON
    encoded = raw[8:].split("#", 1)[0]
    obj = json.loads(proxy_profiles.decode_b64(encoded))
    if not isinstance(obj,dict):
        raise ValueError("VMess JSON must be an object.")
    try:
        user_id = str(uuid.UUID(str(obj["id"])))
    except (ValueError,TypeError,KeyError):
        raise ValueError("VMess config requires UUID.")
    security = str(obj.get("tls") or "none").lower()
    if security not in ("none","tls"):
        raise ValueError("VMess configuration: only plain/TLS currently supported.")
    network = str(obj.get("net") or "tcp").lower()
    def get(key,default=""):
        return server_name if key == "sni" else str(obj.get({"serviceName":"path"}.get(key,key)) or default)
    outbound = {"tag": tag, "protocol": "vmess", "settings": {"vnext": [{
        "address": address, "port": port,
        "users": [{"id": user_id,"alterId":int(obj.get("aid") or 0),
                   "security": str(obj.get("scy") or "auto")}]}]}}
    outbound["streamSettings"] = stream_for("vmess",network,security,get,
                                            server_name)
    return outbound


def build_config(profiles):
    if not profiles:
        raise ValueError("Select at least one Xray-supported outbound.")
    inbounds, outbounds, rules = [], [], []
    seen = set()
    for profile in profiles:
        pid = int(profile["id"])
        if pid in seen:
            raise ValueError("Duplicate profile.")
        seen.add(pid)
        port = listener_port(pid)
        outbounds.append(make_outbound(profile))
        inbounds.append({"tag": f"ems-in-{pid}", "listen": "127.0.0.1",
                         "port":port, "protocol":"socks",
                         "settings":{"auth":"noauth","udp":False}})
        rules.append({"type":"field", "inboundTag":[f"ems-in-{pid}"],
                      "outboundTag":f"ems-out-{pid}"})
    # Critical: NEVER fall back to direct WAN access when outbound dies.
    outbounds.append({"tag":"ems-block","protocol":"blackhole"})
    # Xray otherwise uses the first outbound for unmatched traffic.
    rules.append({"type":"field","network":"tcp,udp","outboundTag":"ems-block"})
    return {"log":{"loglevel":"warning"}, "inbounds":inbounds,
            "outbounds":outbounds, "routing":{
                "domainStrategy":"AsIs", "rules":rules,
                "domainMatcher":"hybrid"}}


def redact(text):
    # Never expose credentials from core logs/UI.
    return text.replace("\r", " ").replace("\n", " ")[:220]


def validate(config, data):
    root=Path(data)
    root.mkdir(parents=True,exist_ok=True)
    path=root/"xray-candidate.json"
    path.write_text(json.dumps(config,ensure_ascii=False,indent=2))
    path.chmod(0o600)
    try:
        check=subprocess.run([BIN,"run","-test","-config",str(path)],
                             capture_output=True,text=True,timeout=20)
    except (OSError,subprocess.TimeoutExpired) as ex:
        path.unlink(missing_ok=True)
        raise RuntimeError("Xray executable missing or validation timed out.") from ex
    if check.returncode:
        path.unlink(missing_ok=True)
        raise ValueError("Xray rejected configuration (review core logs locally).")
    return path


def start(data, profile_ids):
    global _PROCESS, _LOG, _CONFIG, _LAST
    with _LOCK:
        if _PROCESS and _PROCESS.poll() is None:
            raise RuntimeError("Stop current Xray session before applying another set.")
        ids=[int(x) for x in profile_ids]
        if not ids:
            raise ValueError("Select an outbound.")
        if len(ids)>50:
            raise ValueError("Too many profiles.")
        profiles=[proxy_profiles.detail(data,x) for x in ids]
        config=build_config(profiles)
        candidate=validate(config,data)
        log_path=Path(data)/"xray-core.log"
        log_file=open(log_path,"ab",buffering=0)
        os.chmod(log_path,0o600)
        try:
            process=subprocess.Popen([BIN,"run","-config",str(candidate)],
                         stdin=subprocess.DEVNULL,stdout=log_file,
                         stderr=log_file,close_fds=True)
            time.sleep(0.35)
            if process.poll() is not None:
                raise RuntimeError("Xray exited immediately. Check core log in private volume.")
        except Exception:
            log_file.close()
            candidate.unlink(missing_ok=True)
            raise
        _PROCESS=process
        _LOG=log_file
        _CONFIG=candidate
        _LAST="running"
        (Path(data)/"xray-desired.json").write_text(json.dumps({"profile_ids":ids,"enabled":True}))
        (Path(data)/"xray-desired.json").chmod(0o600)
        return {"pid":process.pid,"listeners":[{"profile":p["name"],
                       "id":p["id"],"socks_port":listener_port(p["id"])}
                       for p in profiles]}


def stop(data=None):
    global _PROCESS,_LOG,_CONFIG,_LAST
    with _LOCK:
        proc=_PROCESS
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=3)
        if _LOG:
            _LOG.close()
        _PROCESS=None
        _LOG=None
        _LAST="stopped"
        if data is not None:
            desired=Path(data)/"xray-desired.json"
            desired.write_text(json.dumps({"profile_ids":[],"enabled":False}))
            desired.chmod(0o600)
        # Do not delete active config file: used for inspection after restart.
        return {"running":False}


def status(data):
    with _LOCK:
        proc=_PROCESS
        is_up=bool(proc and proc.poll() is None)
        return {"running":is_up,"core_available":Path(BIN).exists(),
                "pid":proc.pid if is_up else None,
                "message":_LAST,
                "configured":(Path(data)/"xray-candidate.json").exists()}


def probe(data, profile_id):
    """Actual HTTPS request over the profile's Xray SOCKS5 inbound.

    curl must fail on HTTP errors, connection timeout and proxy errors.
    Never report Xray running merely because port is open.
    """
    with _LOCK:
        if not (_PROCESS and _PROCESS.poll() is None):
            raise RuntimeError("Xray is not running.")
        path=Path(data)/"xray-candidate.json"
        if not path.exists():
            raise RuntimeError("No running configuration file.")
        config=json.loads(path.read_text())
        port=listener_port(profile_id)
        if not any(x["port"]==port for x in config["inbounds"]):
            raise ValueError("Profile is not part of the active Xray instance.")
    try:
        done=subprocess.run(["curl","--silent","--show-error","--fail",
          "--max-time","12","--socks5-hostname",f"127.0.0.1:{port}",
          "https://api.ipify.org"],text=True,capture_output=True,timeout=15)
    except (OSError,subprocess.TimeoutExpired) as e:
        raise RuntimeError("SOCKS test command failed or timed out.") from e
    if done.returncode:
        return {"success":False,"error":"Remote test failed. Inspect remote endpoint and tunnel."}
    try:
        ip=str(ipaddress.ip_address(done.stdout.strip()))
    except ValueError:
        return {"success":False,"error":"Remote IP test returned an invalid response."}
    return {"success":True,"exit_ip":ip,"source":"Observed via SOCKS5 HTTPS ipify"}


def recover(data):
    """Restore only explicitly enabled profiles after planned image upgrade/restart."""
    state=Path(data)/"xray-desired.json"
    if not state.exists():
        return "No enabled Xray session saved."
    try:
        saved=json.loads(state.read_text())
        if not saved.get("enabled"):
            return "Xray stopped by administrator."
        ids=saved.get("profile_ids",[])
        start(data,ids)
        return "Saved Xray session restored."
    except (ValueError,RuntimeError,LookupError,OSError,TypeError) as err:
        return "Xray restore FAILED; fail-closed, no direct WAN fallback. " + redact(str(err))
