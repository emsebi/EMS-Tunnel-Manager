"""Single-peer WireGuard lab panel; isolated Docker network namespace."""
import atexit
import argparse
import getpass
import json
import sys
import urllib.request
import base64
import hmac
import ipaddress
import os
import re
from pathlib import Path
import secrets
import subprocess
import threading
import time
from urllib.parse import urlsplit

from flask import Flask, Response, abort, render_template_string, request, send_from_directory, redirect
from werkzeug.security import generate_password_hash, check_password_hash
from tunnelctl import generate_keys, render, valid_pubkey
from diagnostics import handshake_status
import multipath_web
import proxy_web
import ingress_web
import wg_inbounds_web
import paqet_web
import xray_web
import xray_runtime
import topology_web
import simple_web

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 32768
DATA = Path(os.environ.get("EMS_DATA", "/data"))
CONF = DATA / "wg0.conf"
BOOTSTRAP_FILE = DATA / "setup-code"
# No shared/default login password: first-run setup requires a one-time console code.
PASSWORD_FILE = DATA / "admin-password.hash"
PUBLIC_URL = os.environ.get("EMS_PUBLIC_URL", "http://localhost:8096")
APP_VERSION = "0.3.0-lab"
RELEASES_URL = "https://api.github.com/repos/emsebi/EMS-Tunnel-Manager/releases/latest"
CSRF = secrets.token_urlsafe(32)
LOCK = threading.Lock()

def run(*args, timeout=15):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=timeout).stdout

def up():
    run("wg-quick", "up", str(CONF))

def down():
    run("wg-quick", "down", str(CONF))

def live():
    try:
        run("wg", "show", "wg0", "public-key", timeout=4)
        return True
    except (OSError, subprocess.SubprocessError):
        return False

def status():
    try:
        rows = handshake_status(run("wg", "show", "wg0", "latest-handshakes", timeout=4))
        return "online" if any(row["recent"] for row in rows) else "waiting"
    except (OSError, ValueError, subprocess.SubprocessError):
        return "offline"

def admin_ok():
    auth = request.authorization
    return bool(auth and auth.type == "basic" and auth.username == admin_username() and
                password_matches(auth.password or ""))

def admin_credentials():
    if not PASSWORD_FILE.exists():
        return "admin", ""
    value = PASSWORD_FILE.read_text().strip()
    if value.startswith("{"):
        record = json.loads(value)
        return record["username"], record["hash"]
    return "admin", value

def admin_username():
    return admin_credentials()[0]

def valid_admin_username(name):
    return bool(re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", name))

def password_matches(password):
    _, digest = admin_credentials()
    return bool(digest and check_password_hash(digest, password))

def needs_password_change():
    return not PASSWORD_FILE.exists()

def bootstrap_setup_code():
    """A single setup code persists across restarts until the first password is chosen."""
    if PASSWORD_FILE.exists():
        return
    if not BOOTSTRAP_FILE.exists():
        fd = os.open(BOOTSTRAP_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_urlsafe(18))
    print("EMS FIRST START: setup code = " + BOOTSTRAP_FILE.read_text().strip(),
          flush=True)
    print("Open /admin, enter setup code and choose your admin password.", flush=True)

def setup_page(message=""):
    return render_template_string("""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/static/style.css"></head><body><main>
<section class="panel"><h1>First-time admin setup / راه‌اندازی اولیه</h1>
<p>Read your one-time setup code from the container terminal:
<code>cat /data/setup-code</code></p>
<p>Then set your own admin password. No preset/default password exists.</p>
{% if message %}<p role="alert">{{message}}</p>{% endif %}
<form method="post" action="/admin/setup">
<input type="hidden" name="csrf" value="{{csrf}}">
<label>One-time setup code<input type="text" name="code" required autocomplete="off"></label>
<label>Administrator username<input type="text" name="username" value="admin" required maxlength="64" pattern="[A-Za-z0-9_.-]+"></label>
<label>New password (6+ characters)<input type="password" name="new" minlength="6" maxlength="128" required></label>
<label>Confirm password<input type="password" name="confirm" minlength="6" maxlength="128" required></label>
<button type="submit">Set admin password / ایجاد رمز</button>
</form></section></main></body></html>""",csrf=CSRF,message=message)

@app.route("/admin/setup", methods=["POST"])
def admin_setup():
    if PASSWORD_FILE.exists():
        abort(403)
    if not hmac.compare_digest(request.form.get("csrf", ""), CSRF):
        abort(403)
    try:
        code = BOOTSTRAP_FILE.read_text().strip()
    except OSError:
        abort(503)
    if not hmac.compare_digest(request.form.get("code", ""), code):
        time.sleep(0.5)
        return setup_page("Invalid setup code / کد راه‌اندازی اشتباه است"), 403
    username = request.form.get("username", "admin").strip()
    if not valid_admin_username(username):
        return setup_page("Invalid administrator username"), 400
    new = request.form.get("new", "")
    if not (6 <= len(new) <= 128) or new != request.form.get("confirm"):
        return setup_page("Password must be 6-128 characters and match confirmation"), 400
    with LOCK:
        if PASSWORD_FILE.exists():
            abort(403)
        save_admin_password(new, username)
        BOOTSTRAP_FILE.unlink(missing_ok=True)
    return Response("Account created. Open /admin and sign in.",
                    303, {"Location": "/admin"})

def save_admin_password(password, username=None):
    username = admin_username() if username is None else username
    if not valid_admin_username(username):
        raise ValueError("Invalid administrator username")
    tmp = DATA / "admin-password.new"
    tmp.write_text(json.dumps({"username": username, "hash": generate_password_hash(password)}))
    tmp.chmod(0o600)
    tmp.replace(PASSWORD_FILE)

def check_release():
    """Read-only release metadata; never execute downloaded code from the web UI."""
    req = urllib.request.Request(RELEASES_URL, headers={"User-Agent": "EMS-Tunnel-Manager/" + APP_VERSION,
                                                        "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=5) as response:
        result = json.load(response)
    return str(result.get("tag_name", "")), str(result.get("html_url", ""))

def reset_password_cli():
    """Rotate the persistent web admin password with no current-password requirement."""
    os.umask(0o077)
    DATA.mkdir(parents=True, exist_ok=True)
    username = input(f"Administrator username [{admin_username()}]: ").strip() or admin_username()
    if not valid_admin_username(username):
        raise SystemExit("Invalid administrator username")
    one = getpass.getpass("New EMS admin password (6-128 characters): ")
    two = getpass.getpass("Repeat password: ")
    if one != two or not (6 <= len(one) <= 128) :
        raise SystemExit("Password mismatch or invalid new password")
    save_admin_password(one, username)
    BOOTSTRAP_FILE.unlink(missing_ok=True)
    print("Admin password reset. Sign in using the new password; old browser Basic credentials may need clearing.")

def challenge():
    return Response("Admin authentication required", 401,
                    {"WWW-Authenticate": 'Basic realm="EMS Tunnel Admin"'})

@app.after_request
def headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>EMS Tunnel</title>
<link rel="manifest" href="/manifest.webmanifest"><link rel="icon" href="/static/icon.svg">
<link rel="stylesheet" href="/static/style.css"></head><body><main>
<header><strong>EMSebi · Tunnel</strong><button id="lang" type="button">FA / EN</button></header>
<h1 data-fa="وضعیت اتصال">Tunnel status</h1>
<section class="panel"><div class="status {{ state }}" id="state">{{ state }}</div>
<p data-fa="وضعیت بر اساس آخرین ارتباط WireGuard است.">Status reflects recent WireGuard handshake.</p>
<button type="button" onclick="location.reload()" data-fa="به‌روزرسانی">Refresh</button></section>
{% if admin %}<section class="panel"><h2>Admin / مدیریت</h2>
<p>Local public key (share only this key):</p><code>{{ key }}</code>
{% if message %}<p>{{ message }}</p>{% endif %}
<form method="post"><input type="hidden" name="csrf" value="{{ csrf }}">
<label>Local tunnel address<input name="local_ip" placeholder="10.222.0.1/30" required></label>
<label>Remote tunnel IP<input name="remote_ip" placeholder="10.222.0.2" required></label>
<label>Peer public key<input name="remote_key" required></label>
<label>Peer endpoint (IPv4 or DNS)<input name="endpoint" required></label>
<label>Peer UDP port<input name="remote_port" type="number" min="1" max="65535" value="51820" required></label>
<button type="submit" name="action" value="apply">Apply / replace tunnel</button></form>
<form method="post"><input type="hidden" name="csrf" value="{{ csrf }}">
<button name="action" value="stop">Stop tunnel</button></form>
<p>Only peer /32 is enabled; LAN routes and firewall remain administrator-managed.</p>
<p><a href="/admin/tunnels"><strong>Manage multiple tunnels / مدیریت چند تانل</strong></a></p>
<p><a href="/admin/password">Change admin password</a></p>
<h3>Updates / آپدیت</h3><p>Installed version: {{ version }}</p>
<form method="post" action="/admin/check-update"><input type="hidden" name="csrf" value="{{ csrf }}">
<button type="submit">Check updates / بررسی آپدیت</button></form>
<p>Image replacement on RouterOS requires a verified image + restart; do not overwrite the running container.</p>
<h3>Share user panel</h3><p>{{ public_url }}</p><img width="180" height="180" src="/qr" alt="QR code">
</section>{% endif %}
<footer><a href="/" data-fa="صفحه کاربر">User</a> · <a href="/admin">Admin</a> ·
<small>EMSebi · Ebrahim Mamani · <a href="https://github.com/emsebi/EMS-Tunnel-Manager" target="_blank" rel="noopener noreferrer">★ GitHub</a> · <a href="https://t.me/EMSebi" target="_blank" rel="noopener noreferrer">Telegram</a> · <a href="https://reymit.ir/EMSebi" target="_blank" rel="noopener noreferrer">Donate / حمایت</a></small></footer></main><script src="/static/ui.js"></script></body></html>"""

def page(admin=False, message=""):
    return render_template_string(PAGE, state=status(), admin=admin, message=message,
        key=(DATA / "public.key").read_text().strip() if admin else "",
        csrf=CSRF, public_url=PUBLIC_URL, version=APP_VERSION)

@app.get("/")
def home():
    return page()

@app.get("/healthz")
def health():
    return {"ok": True}

@app.get("/manifest.webmanifest")
def manifest():
    return send_from_directory(app.static_folder, "manifest.webmanifest")

@app.get("/sw.js")
def worker():
    return send_from_directory(app.static_folder, "sw.js", mimetype="text/javascript")

@app.get("/admin/password")
def change_password():
    if needs_password_change():
        return setup_page()
    if not admin_ok():
        return challenge()
    return password_page()

@app.get("/qr")
def qr():
    if not admin_ok():
        return challenge()
    if needs_password_change():
        abort(403)
    result = subprocess.run(["qrencode", "-o", "-", "-s", "5", "--", PUBLIC_URL],
                            capture_output=True, check=True, timeout=5)
    return Response(result.stdout, mimetype="image/png")

def password_page(message=""):
    return render_template_string("""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/static/style.css"></head><body><main><section class="panel"><h1>Change admin password / تغییر رمز مدیر</h1><p>{{message}}</p><form method="post" action="/admin"><input type="hidden" name="csrf" value="{{csrf}}"><label>Administrator username<input type="text" name="username" value="{{username}}" required maxlength="64" pattern="[A-Za-z0-9_.-]+"></label><label>Current password<input type="password" name="current" required></label><label>New password<input type="password" name="new" minlength="6" required></label><label>Confirm password<input type="password" name="confirm" minlength="6" required></label><button name="action" value="password">Save / ذخیره</button></form></section></main></body></html>""",message=message,csrf=CSRF,username=admin_username())

@app.post("/admin/check-update")
def admin_check_update():
    if not admin_ok():
        return challenge()
    if needs_password_change():
        abort(403)
    if not hmac.compare_digest(request.form.get("csrf", ""), CSRF):
        abort(403)
    try:
        tag, url = check_release()
        if not tag:
            return page(True, "No published release is available.")
        if not url.startswith("https://github.com/emsebi/EMS-Tunnel-Manager/releases/"):
            return page(True, "Release metadata URL was rejected.")
        return page(True, "Latest published release: " + tag +
                    ". Review release: " + url + ". Installation is not automatic yet.")
    except (OSError, ValueError, json.JSONDecodeError):
        return page(True, "Update check could not reach GitHub. Current installation was unchanged.")

@app.get("/admin/legacy")
def legacy_admin():
    if needs_password_change():
        return setup_page()
    if not admin_ok():
        return challenge()
    return page(True)

@app.route("/admin", methods=["GET", "POST"])
def admin():
    if needs_password_change():
        if request.method == "GET":
            return setup_page()
        abort(403)
    if not admin_ok():
        return challenge()
    if request.method == "GET":
        return redirect("/admin/manage/users", code=302)
    if not hmac.compare_digest(request.form.get("csrf", ""), CSRF):
        abort(403)
    with LOCK:
        if request.form.get("action") == "password":
            username = request.form.get("username",admin_username()).strip()
            if not valid_admin_username(username):
                return password_page("Invalid administrator username"), 400
            new = request.form.get("new","")
            if not password_matches(request.form.get("current","")) or len(new)<6 or len(new)>128 or new!=request.form.get("confirm"):
                return password_page("Use a different password (6–128 characters), enter current password and confirm."), 400
            save_admin_password(new, username)
            return challenge()
        if needs_password_change():
            return password_page(), 403
        try:
            if request.form.get("action") == "stop":
                if live():
                    down()
                CONF.unlink(missing_ok=True)
                return page(True, "Tunnel stopped")
            if request.form.get("action") != "apply":
                abort(400)
            local = ipaddress.IPv4Interface(request.form["local_ip"])
            remote = ipaddress.IPv4Address(request.form["remote_ip"])
            if local.ip in (local.network.network_address, local.network.broadcast_address) or remote in (local.network.network_address, local.network.broadcast_address):
                raise ValueError("Use host addresses")
            key = valid_pubkey(request.form["remote_key"].strip())
            if key == (DATA / "public.key").read_text().strip():
                raise ValueError("Peer must have a different public key")
            config = render(str(local), str(remote), key, request.form["endpoint"].strip(),
                            int(request.form["remote_port"]), private_key=(DATA / "private.key").read_text().strip())["wg_conf"]
            config = config.replace("ListenPort = " + str(int(request.form["remote_port"])), "ListenPort = 51820", 1)
        except (ValueError, KeyError, OSError):
            return page(True, "Invalid peer configuration"), 400
        old = CONF.read_bytes() if CONF.exists() else None
        try:
            if live():
                down()
            tmp = DATA / "wg0.new"
            tmp.write_text(config)
            tmp.chmod(0o600)
            tmp.replace(CONF)
            up()
        except (OSError, subprocess.SubprocessError):
            if live():
                try:
                    down()
                except (OSError, subprocess.SubprocessError):
                    return page(True, "Tunnel error; inspect locally before retrying"), 500
            CONF.unlink(missing_ok=True)
            if old is not None:
                CONF.write_bytes(old)
                CONF.chmod(0o600)
                try:
                    up()
                except (OSError, subprocess.SubprocessError):
                    pass
            return page(True, "Apply failed; previous configuration restoration attempted"), 500
        return page(True, "Configuration applied; check peer handshake")

multipath_web.register(app, sys.modules[__name__])
proxy_web.register(app, sys.modules[__name__])
ingress_web.register(app, sys.modules[__name__])
wg_inbounds_web.register(app, sys.modules[__name__])
paqet_web.register(app, sys.modules[__name__])
xray_web.register(app, sys.modules[__name__])
topology_web.register(app, sys.modules[__name__])
simple_web.register(app, sys.modules[__name__])

if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "reset-password":
        reset_password_cli()
        raise SystemExit(0)
    if len(sys.argv) == 2 and sys.argv[1] == "status":
        print(json.dumps({"version": APP_VERSION, "password_file": PASSWORD_FILE.exists(),
                          "tunnel_config": CONF.exists()}))
        raise SystemExit(0)
    if len(sys.argv) != 1:
        raise SystemExit("Usage: python3 webapp.py [reset-password|status]")
    parsed = urlsplit(PUBLIC_URL)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
        raise SystemExit("Invalid EMS_PUBLIC_URL")
    os.umask(0o077)
    DATA.mkdir(parents=True, exist_ok=True)
    bootstrap_setup_code()
    if not (DATA / "private.key").exists():
        generate_keys(DATA)
    # Bootstrap only known routing policies; a stopped tunnel stays fail-closed.
    for iface, error in multipath_web.multipath.recover(DATA):
        print(f"EMS route recovery failed for {iface}: {error}", flush=True)
    if CONF.exists():
        try:
            up()
        except (OSError, subprocess.SubprocessError):
            print("Saved tunnel did not start; inspect configuration locally")
    print("EMS Xray recovery:", xray_runtime.recover(DATA), flush=True)
    atexit.register(xray_runtime.stop)
    app.run(host="0.0.0.0", port=8080, threaded=True, debug=False)
