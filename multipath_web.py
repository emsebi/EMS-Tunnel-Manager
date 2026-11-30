"""Admin-only multi-tunnel pages for the existing Flask application."""
import html
import ipaddress
import json
import subprocess
from flask import abort, redirect, render_template_string, request, Response
import multipath

STYLE = """<style>
body{background:#101827;color:#e6edf6;font:15px system-ui;margin:0}
main{max-width:980px;margin:18px auto;padding:16px}
h1{font-size:25px}section{background:#1d2939;border:1px solid #34445a;
border-radius:14px;padding:18px;margin:15px 0}
a{color:#a5c9ff}input,button,select{font:inherit;padding:10px;border-radius:8px;
border:1px solid #536682}input{width:100%;background:#0e1929;color:white;
box-sizing:border-box}button{background:#78a8f4;color:#101827;cursor:pointer}
label{display:block;margin:10px 0}table{border-collapse:collapse;width:100%}
th,td{text-align:left;padding:9px;border-bottom:1px solid #34445a}
.status{font-weight:bold}.connected{color:#71d99c}.stopped{color:#f4ae9a}
.waiting{color:#e6c97b}small,.hint{color:#b7c8db}.actions{display:flex;gap:6px;flex-wrap:wrap}
.actions form{margin:0}pre{white-space:pre-wrap;overflow-wrap:anywhere}
</style>"""

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>EMS Tunnel Manager - Multiple Tunnels</title>""" + STYLE + """
<main><p><a href="/">← Status</a> · <a href="/admin/legacy">Legacy WG0 setup</a></p><h1>EMS Tunnel Manager · Multiple Tunnels</h1>
<p class="hint">One container. Named WireGuard tunnels, independent UDP ports and live telemetry.
Other transports (VLESS/VMess/BackPack) and RouterOS policy forwarding are not implemented yet.</p>
{% if notice %}<section>{{notice}}</section>{% endif %}
<section><h2>Configured tunnels</h2>
<table><tr><th>Name</th><th>Interface / server</th><th>Status</th>
<th>Traffic</th><th>Actions</th></tr>
{% for t in items %}
<tr><td><strong>{{t.name}}</strong></td>
<td>{{t.interface}} · {{t.endpoint}}:{{t.remote_port}}<br>
<small>Local UDP {{t.listen_port}} · Peer {{t.remote}} · Route ID {{t.source_identity or "legacy"}}</small></td>
<td><span class="status {{t.stats.state}}">{{t.stats.state}}</span>
{% if t.stats.handshake_age != None %}<br><small>Handshake {{t.stats.handshake_age}} s ago</small>{% endif %}</td>
<td>{{t.stats.rx_bytes}} RX / {{t.stats.tx_bytes}} TX</td>
<td class="actions">
<form method="post" action="/admin/tunnels/action">
<input type=hidden name=csrf value="{{csrf}}">
<input type=hidden name=interface value="{{t.interface}}">
<button name=action value=start>Start</button>
<button name=action value=stop>Stop</button>
<button name=action value=ping>Ping</button>
<button name=action value=bandwidth>Bandwidth</button>
</form>
<a href="/admin/tunnels/{{t.interface}}/remote">Destination config</a>
<a href="/admin/tunnels/{{t.interface}}/setup-script">Server setup script</a>
</td></tr>
{% endfor %}</table>
{% if not items %}<p>No tunnels created yet.</p>{% endif %}
</section>
<section><h2>Add WireGuard tunnel / ایجاد تانل</h2>
<p class="hint">Enter your remote server details; both sides' WireGuard keys and configs
will be generated. Download the remote config, install it on the destination server
and start both ends. UDP port must be reachable.</p>
<form method="post" action="/admin/tunnels/add">
<input type=hidden name=csrf value="{{csrf}}">
<label>Friendly tunnel name<input name=name required pattern="[A-Za-z0-9][A-Za-z0-9_-]*" placeholder="Germany-01"></label>
<label>Destination server IP or DNS<input name=host required placeholder="vpn.example.com"></label>
<label>Destination WireGuard UDP port<input type=number name=port value=51820 min=1 max=65535 required></label>
<label>Local tunnel IP/CIDR<input name=local required value="{{local_hint}}"></label>
<label>Destination tunnel IP<input name=remote required value="{{remote_hint}}"></label>
<button type=submit>Create tunnel pair</button></form>
</section>
<section><h2>Route / Gateway model</h2>
<p><a href="/admin/tunnels/routeros.rsc">Download RouterOS policy template for all tunnels</a></p>
<p><strong>MikroTik remains the only source of user and route decisions.</strong>
No users, address-lists or profile mappings are created here.</p>
<p>On Linux Docker, each WireGuard interface is a separate engine within the same container.
To send user traffic into a specific tunnel, RouterOS must tag/identify traffic and
the host/container needs verified ingress routing, return NAT and leak protection.
<strong>The current build does not yet configure full-IP routing for client Internet breakout.</strong></p>
<p>Use ping and iperf3 checks to validate the peer first; the bandwidth test needs
<code>iperf3 -s</code> on the destination tunnel IP.</p>
</section>
</main>"""


def register(app, main):
    def authorized():
        if main.needs_password_change():
            return False
        return main.admin_ok()

    def guard():
        if not authorized():
            return main.challenge()
        return None

    def csrf():
        if not main.hmac.compare_digest(request.form.get("csrf", ""), main.CSRF):
            abort(403)

    def view(message=""):
        items = []
        existing = multipath.profiles(main.DATA)
        for t in existing:
            t = dict(t)
            t["stats"] = multipath.telemetry(main.DATA, t["interface"])
            items.append(t)
        count = len(existing) + 1
        return render_template_string(PAGE, csrf=main.CSRF, notice=message,
                                      items=items, local_hint=f"10.222.{count}.1/30",
                                      remote_hint=f"10.222.{count}.2")

    @app.get("/admin/tunnels")
    def multiple_tunnels():
        denied = guard()
        return denied if denied is not None else view()

    @app.post("/admin/tunnels/add")
    def add_tunnel():
        denied = guard()
        if denied is not None:
            return denied
        csrf()
        try:
            t = multipath.init_pair(main.DATA,
                    name=request.form["name"].strip(),
                    host=request.form["host"].strip(),
                    port=int(request.form["port"]),
                    local=request.form["local"].strip(),
                    remote=request.form["remote"].strip())
            return redirect("/admin/tunnels/" + t["interface"] + "/remote", code=303)
        except (ValueError, KeyError, OSError, subprocess.SubprocessError) as err:
            return view("Unable to create tunnel: " + str(err)), 400

    @app.get("/admin/tunnels/routeros.rsc")
    def routeros_template_download():
        denied = guard()
        if denied is not None:
            return denied
        payload = multipath.policyctl.routeros_template(multipath.profiles(main.DATA))
        return Response(payload, mimetype="text/plain",
                        headers={"Content-Disposition":'attachment; filename="ems-routeros-policy.rsc"',
                                 "Cache-Control":"no-store"})

    @app.get("/admin/tunnels/<iface>/remote")
    def remote_config(iface):
        denied = guard()
        if denied is not None:
            return denied
        try:
            config = multipath.export_remote(main.DATA, iface)
            entry = multipath.item(main.DATA, iface)
        except (ValueError, OSError):
            abort(404)
        return Response(config, mimetype="text/plain",
                        headers={"Content-Disposition":f'attachment; filename="{entry["name"]}-destination.conf"',
                                 "Cache-Control":"no-store"})

    @app.get("/admin/tunnels/<iface>/setup-script")
    def destination_setup_script(iface):
        denied = guard()
        if denied is not None:
            return denied
        try:
            content = multipath.destination_script(main.DATA, iface)
            entry = multipath.item(main.DATA, iface)
        except (ValueError, OSError):
            abort(404)
        return Response(content, mimetype="text/x-shellscript",
                        headers={"Content-Disposition":f'attachment; filename="{entry["name"]}-server-setup.sh"',
                                 "Cache-Control":"no-store"})

    @app.post("/admin/tunnels/action")
    def tunnel_action():
        denied = guard()
        if denied is not None:
            return denied
        csrf()
        iface = request.form.get("interface", "")
        action = request.form.get("action", "")
        try:
            if action == "start":
                message = multipath.start(main.DATA, iface)
            elif action == "stop":
                message = multipath.stop(main.DATA, iface)
            elif action in ("ping", "bandwidth"):
                info = multipath.test(main.DATA, iface, bandwidth=action == "bandwidth")
                message = json.dumps(info, ensure_ascii=False)
            else:
                abort(400)
        except (ValueError, OSError, subprocess.SubprocessError) as err:
            message = "Action failed: " + str(err)
        return view(message)
