#!/usr/bin/env python3
"""EMS Tunnel Manager admin control-plane (stdlib, local persistent state).

The web UI stores tunnel definitions and renders deployment instructions.
Transport establishment and on-router update installation are NOT yet wired.
"""
import argparse
import base64
import hashlib
import hmac
import html
import json
import os
from pathlib import Path
import secrets
import sqlite3
import sys
import time
import urllib.request
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

VERSION = "0.1.0-dev"
DATA = Path(os.getenv("EMS_DATA_DIR", "/data"))
DB = DATA / "ems.sqlite3"
PORT = int(os.getenv("EMS_PORT", "8080"))
BIND = os.getenv("EMS_BIND", "0.0.0.0")
SESSION_AGE = 8 * 3600
CSRF = None


def password_hash(password, salt=None):
    if len(password) < 12:
        raise ValueError("Password must contain at least 12 characters")
    salt = salt or os.urandom(16)
    result = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 400000)
    return salt.hex() + ":" + result.hex()


def verify_password(password, stored):
    try:
        salt, _ = stored.split(":", 1)
        return hmac.compare_digest(password_hash(password, bytes.fromhex(salt)), stored)
    except (ValueError, TypeError):
        return False


def connect():
    DATA.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB, timeout=15)
    db.row_factory = sqlite3.Row
    return db


def setup():
    with connect() as db:
        db.execute("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        db.execute("""CREATE TABLE IF NOT EXISTS tunnels(
            id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, engine TEXT NOT NULL,
            host TEXT NOT NULL, port INTEGER NOT NULL, created INTEGER NOT NULL)""")
        db.execute("CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, kind TEXT, at INTEGER)")
        db.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('session_key',?)",
                   (secrets.token_hex(32),))


def get_setting(key):
    with connect() as db:
        row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else None


def set_password(password):
    encoded = password_hash(password)
    with connect() as db:
        db.execute("INSERT INTO settings(key,value) VALUES('admin_password',?) "
                   "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (encoded,))
        # Rotate signed cookies on each password change, invalidating old sessions.
        db.execute("UPDATE settings SET value=? WHERE key='session_key'",
                   (secrets.token_hex(32),))
        db.execute("INSERT INTO events(kind,at) VALUES('password-reset',?)", (int(time.time()),))


def esc(value):
    return html.escape(str(value), quote=True)


def record_tunnel(name, engine, host, port):
    import re
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}", name):
        raise ValueError("Invalid tunnel name")
    if engine not in ("wireguard", "vless", "vmess", "backpack", "backhaul"):
        raise ValueError("Unsupported engine")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.:-]{0,252}", host):
        raise ValueError("Invalid server address")
    if not 1 <= port <= 65535:
        raise ValueError("Invalid server port")
    with connect() as db:
        db.execute("INSERT INTO tunnels(name,engine,host,port,created) VALUES(?,?,?,?,?)",
                   (name, engine, host, port, int(time.time())))


def list_tunnels():
    with connect() as db:
        return [dict(x) for x in db.execute("SELECT * FROM tunnels ORDER BY id")]


def release_info():
    # HTTPS GitHub public metadata. Does not execute remote code or install releases.
    url = "https://api.github.com/repos/emsebi/EMS-Tunnel-Manager/releases/latest"
    request = urllib.request.Request(url, headers={"User-Agent": "EMS-Tunnel-Manager/" + VERSION})
    with urllib.request.urlopen(request, timeout=4) as response:
        obj = json.load(response)
    return {"tag": str(obj.get("tag_name", "")),
            "url": str(obj.get("html_url", ""))}


def page(body, title="EMS Tunnel Manager"):
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>""" + esc(title) + """</title><style>
body{font:16px system-ui,sans-serif;max-width:900px;margin:30px auto;padding:0 15px;
background:#0d1524;color:#ecf1fa}h1{font-size:1.55rem}
section{background:#172337;border:1px solid #2b405c;border-radius:15px;
padding:18px;margin:18px 0}label{display:block;margin:12px 0}input,select,button{
font:inherit;padding:10px;border-radius:8px;border:1px solid #64748b}
input,select{display:block;width:100%;max-width:450px;background:#0e1828;color:white;
box-sizing:border-box}button{background:#3185df;color:white;border:0;cursor:pointer}
a{color:#9fcbff}small{color:#b8c4d9}table{width:100%;border-collapse:collapse}
td,th{padding:9px;border-bottom:1px solid #32435c;text-align:left}
</style><body>""" + body + "</body></html>"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        if os.getenv("EMS_ACCESS_LOG", "false").lower() == "true":
            super().log_message(format, *args)

    def response(self, text, status=200, cookie=None):
        data = text.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(data)

    def redirect(self, dest, cookie=None):
        self.send_response(303)
        self.send_header("Location", dest)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()

    def cookie_valid(self):
        jar = SimpleCookie()
        try:
            jar.load(self.headers.get("Cookie", ""))
            value = jar["ems_session"].value
            timestamp, signature = value.split(".", 1)
            stamp = int(timestamp)
            key = get_setting("session_key")
            expected = hmac.new(bytes.fromhex(key), timestamp.encode(), hashlib.sha256).hexdigest()
            return (0 <= time.time() - stamp < SESSION_AGE
                    and hmac.compare_digest(signature, expected))
        except (KeyError, ValueError, TypeError):
            return False

    def session_cookie(self):
        stamp = str(int(time.time()))
        token = hmac.new(bytes.fromhex(get_setting("session_key")),
                         stamp.encode(), hashlib.sha256).hexdigest()
        secure = "; Secure" if os.getenv("EMS_COOKIE_SECURE", "false").lower() == "true" else ""
        return (f"ems_session={stamp}.{token}; HttpOnly; SameSite=Strict; "
                f"Path=/; Max-Age={SESSION_AGE}{secure}")

    def form(self):
        size = int(self.headers.get("Content-Length", "0"))
        if size < 1 or size > 10000:
            raise ValueError("Invalid form size")
        return {k:v[0] for k,v in parse_qs(self.rfile.read(size).decode(),
                                           keep_blank_values=True).items()}

    def csrf_field(self):
        # Single-instance random startup token; reset on restart.
        return '<input type="hidden" name="csrf" value="' + CSRF + '">'

    def do_GET(self):
        if self.path == "/healthz":
            return self.response("OK")
        if not get_setting("admin_password"):
            return self.response(page("<h1>Admin setup required</h1>"
                "<p>Run: <code>python3 server.py reset-password</code> in the container.</p>"), 503)
        if not self.cookie_valid():
            return self.response(page("<h1>EMS Tunnel Manager</h1><section><form method=post "
              "action=/login><label>Password<input type=password name=password required "
              "autocomplete=current-password></label><button>Sign in</button></form></section>"))
        if self.path == "/":
            rows = "".join("<tr><td>"+esc(x["name"])+"</td><td>"+esc(x["engine"])
                           +"</td><td>"+esc(x["host"])+":"+str(x["port"])
                           +"</td><td>Not deployed</td></tr>" for x in list_tunnels())
            content = ("<h1>EMS Tunnel Manager</h1><small>Version "+esc(VERSION)
                       +" · Admin only · Tunnel provisioning is not active yet</small>"
                       "<section><h2>New tunnel definition</h2><form method=post action=/tunnel>"
                       +self.csrf_field()
                       +"<label>Tunnel name<input name=name required maxlength=40></label>"
                       "<label>Destination host<input name=host required></label>"
                       "<label>Destination port<input name=port type=number value=51820 min=1 max=65535 required></label>"
                       "<label>Transport<select name=engine>"
                       + "".join("<option>"+x+"</option>" for x in
                                 ("wireguard","vless","vmess","backpack","backhaul"))
                       +"</select></label><button>Save draft</button></form></section>"
                       "<section><h2>Configured drafts</h2><table><tr>"
                       "<th>Name</th><th>Engine</th><th>Endpoint</th><th>Status</th>"
                       "</tr>"+rows+"</table></section>"
                       "<section><h2>Updates</h2><p>Checks published releases only; "
                       "never downloads or executes arbitrary code.</p>"
                       "<form method=post action=/check-update>"+self.csrf_field()
                       +"<button>Check for updates</button></form></section>"
                       "<section><h2>Login recovery</h2>"
                       "<p>From container shell: <code>python3 server.py reset-password</code></p>"
                       "</section>")
            return self.response(page(content))
        return self.response(page("<h1>Not found</h1>"),404)

    def do_POST(self):
        try:
            form = self.form()
            if self.path == "/login":
                expected = get_setting("admin_password")
                if expected and verify_password(form.get("password",""), expected):
                    return self.redirect("/",self.session_cookie())
                time.sleep(0.5)
                return self.response(page("<h1>Invalid password</h1><a href=/>Try again</a>"),401)
            if not self.cookie_valid():
                return self.response(page("<h1>Unauthorized</h1>"),401)
            if not hmac.compare_digest(form.get("csrf",""),CSRF):
                return self.response(page("<h1>Invalid CSRF token</h1>"),403)
            if self.path == "/tunnel":
                record_tunnel(form.get("name",""), form.get("engine",""),
                              form.get("host",""), int(form.get("port","0")))
                return self.redirect("/")
            if self.path == "/check-update":
                try:
                    info=release_info()
                    message=("Latest published release: "+esc(info["tag"])
                             +"<p><a rel=noopener href='"+esc(info["url"])
                             +"'>Open release details</a></p>"
                             if info["tag"] else "No published release yet")
                except Exception:
                    message="Release check unavailable. Current image remains unchanged."
                return self.response(page("<h1>Update check</h1><section>"+message
                                          +"</section><a href=/>Back</a>"))
            return self.response(page("Not found"),404)
        except (ValueError, sqlite3.IntegrityError) as exc:
            return self.response(page("<h1>Input error</h1><p>"+esc(exc)
                                      +"</p><a href=/>Back</a>"),400)


def main():
    global CSRF
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("serve")
    sub.add_parser("reset-password")
    sub.add_parser("status")
    args=parser.parse_args()
    setup()
    if args.command=="reset-password":
        import getpass
        password=getpass.getpass("New admin password (min 12 chars): ")
        confirm=getpass.getpass("Confirm password: ")
        if password != confirm:
            parser.error("Passwords do not match")
        try:
            set_password(password)
        except ValueError as exc:
            parser.error(str(exc))
        print("Password reset. All previous sessions invalidated.")
    elif args.command=="status":
        print(json.dumps({"version":VERSION,"password_initialized":bool(get_setting("admin_password")),
                          "tunnels":len(list_tunnels())}))
    else:
        CSRF=secrets.token_hex(24)
        print(f"EMS Tunnel Manager {VERSION} listening on {BIND}:{PORT}",flush=True)
        ThreadingHTTPServer((BIND,PORT),Handler).serve_forever()


if __name__=="__main__":
    main()
