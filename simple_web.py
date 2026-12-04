"""Four-section administrator UI. Native configuration only until an engine is verified."""
import hmac
import json
import sqlite3
import time
from flask import abort, redirect, render_template_string, request, Response, send_file
import connection_model as model
import transport_configs as native
import proxy_profiles as outputs
import xray_runtime as core

NAV = """<nav class="ems-nav" aria-label="مدیریت">
<a href="/admin/manage/users">کاربران</a>
<a href="/admin/manage/tunnels">تانل‌ها</a>
<a href="/admin/manage/outputs">خروجی‌ها</a>
<a href="/admin/manage/routing">مسیریابی</a>
</nav>"""
CSS = """<style>
:root{color-scheme:light;font:14px Tahoma,Arial,sans-serif;background:#f0f4f8;color:#182b43}
*{box-sizing:border-box}body{margin:0}header{background:#14253e;color:white;padding:16px 22px;display:flex;align-items:center;justify-content:space-between;gap:12px}
header a{color:white;font-size:13px}.brand{font-size:20px;font-weight:bold}
.ems-nav{display:flex;flex-wrap:wrap;gap:8px;padding:12px 22px;background:#14253e}
.ems-nav a{color:#dce7f5;padding:9px 18px;text-decoration:none;border:1px solid #53677f;border-radius:8px}
.ems-nav a:hover,.ems-nav a.active{background:#285c99;color:#fff}
main{max-width:1180px;margin:auto;padding:20px}h1{font-size:24px;margin:6px 0 16px}h2{font-size:17px;margin:0 0 12px}
section{border:1px solid #d5e0ec;background:#fff;border-radius:12px;padding:16px;margin:0 0 14px;min-width:0}
.cols{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
label{display:block;font-weight:600;margin:10px 0 4px}input,textarea,select{display:block;width:100%;margin:5px 0 12px;padding:10px;border:1px solid #c9d6e5;background:#f8fafc;border-radius:7px;color:#182b43;font:inherit}
textarea{min-height:100px;resize:vertical;direction:ltr}input[type=checkbox]{width:auto;display:inline}
button,.button{background:#245d9c;color:white;border:0;border-radius:7px;padding:9px 14px;cursor:pointer;text-decoration:none;display:inline-block;font:inherit}
button.secondary,.button.secondary{color:#245d9c;background:#e8eff7}button.danger{background:#9d3e42}button:disabled{opacity:.5;cursor:not-allowed}
a{color:#245d9c}p,.muted{color:#51647a;line-height:1.75}.notice{padding:10px;background:#e2edf9;border-radius:8px;margin:12px 0}
.error{background:#fde9e8;color:#8b2b30}.table-wrap{overflow:auto}table{border-collapse:collapse;width:100%}td,th{padding:10px 8px;text-align:right;border-bottom:1px solid #e4e9ef;white-space:nowrap}th{color:#52657a;font-size:12px}
.actions{display:flex;flex-wrap:wrap;align-items:center;gap:7px}.actions form{display:inline;margin:0}
.hint{font-size:12px;color:#6b7d91}.empty{padding:12px;color:#6b7d91}
[dir=ltr]{text-align:left}details{margin:12px 0}summary{cursor:pointer;color:#285c99}
@media(max-width:720px){.cols{grid-template-columns:1fr}main{padding:12px}.ems-nav{padding:10px}.ems-nav a{padding:8px 11px}header{padding:12px}}
</style>"""
PAGE = """<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>EMS Tunnel Manager</title>
""" + CSS + """
<header><span class="brand">EMS Tunnel Manager</span><a href="/admin/legacy">تنظیمات مدیر</a></header>
""" + NAV + """
<main><h1>{{titles[tab]}}</h1>
{% if notice %}<div class="notice {{'error' if error else ''}}" role="alert">{{notice}}</div>{% endif %}
{% macro hidden(action) %}<input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="action" value="{{action}}">{% endmacro %}
{% macro output_choices(selected) %}<option value="">بدون مسیر (مسدود)</option>{% for o in outbounds %}<option value="{{o.id}}" {% if o.id==selected %}selected{% endif %}>{{o.name}} · {{o.protocol|upper}}</option>{% endfor %}{% endmacro %}
{% macro profile_choices(selected) %}{% for p in profiles %}<option value="{{p.id}}" {% if p.id==selected %}selected{% endif %}>{{p.name}} · {{p.protocol|upper}}</option>{% endfor %}{% endmacro %}
{% if tab=="users" %}
<div class="cols">
<section><h2>{{"ویرایش پروفایل اتصال" if pf.id else "ایجاد پروفایل اتصال"}}</h2>
<form method="get" class="actions"><label>پروتکل<select name="protocol" onchange="this.form.submit()">{% for v in protocols %}<option {% if pf.protocol==v %}selected{% endif %} value="{{v}}">{{v|upper}}</option>{% endfor %}</select></label><noscript><button>انتخاب</button></noscript></form>
<form method="post">{{hidden("save_profile")}}
<input type="hidden" name="id" value="{{pf.id or ''}}"><input type="hidden" name="protocol" value="{{pf.protocol}}">
<label>نام پروفایل<input required name="name" maxlength="64" value="{{pf.name or ''}}"></label>
<div class="cols"><label>پورت<input required type="number" min="1" max="65535" name="port" value="{{pf.port or ''}}"></label>
<label>آدرس Listen<input required name="listen" dir="ltr" value="{{pf.listen or '127.0.0.1'}}"></label></div>
{% if pf.protocol in ("vless","vmess") %}
<div class="cols"><label>Transport<select name="transport">{% for v in ("tcp","ws","grpc") %}<option {% if pf.transport==v %}selected{% endif %}>{{v}}</option>{% endfor %}</select></label>
<label>Security<select name="security">{% for v in ("none","tls","reality") %}<option {% if pf.security==v %}selected{% endif %}>{{v}}</option>{% endfor %}</select></label></div>
<details {% if pf.stream and pf.stream!="{}" %}open{% endif %}><summary>تنظیمات بومی TLS / REALITY / WebSocket / gRPC</summary>
<label>streamSettings (JSON)<textarea name="stream">{{pf.stream or '{}'}}</textarea></label>
<p class="hint">فقط تنظیمات همان Transport و Security مطابق Xray؛ برای TCP بدون TLS مقدار {} کافی است.</p></details>
{% else %}
<label>شبکه VPN / CIDR<input name="network" required dir="ltr" value="{{pf.network or ''}}" placeholder="10.230.10.0/24"></label>
{% if pf.protocol=="ovpn" %}<label>Transport<select name="vpn_transport"><option>udp</option><option {% if pf.transport=="tcp" %}selected{% endif %}>tcp</option></select></label>{% endif %}
<p class="hint">این پروفایل ذخیره می‌شود؛ صدور کلید WireGuard یا گواهی OpenVPN و فعال‌سازی مسیر به Adapter همان موتور نیاز دارد.</p>
{% if pf.protocol=="wireguard" %}<a href="/admin/wg-inbounds">مدیریت WireGuard فعلی</a>{% endif %}
{% endif %}
<div class="actions"><button>ذخیره پروفایل</button>{% if pf.id %}<a href="/admin/manage/users">انصراف</a>{% endif %}</div></form></section>
<section><h2>{{"ویرایش کاربر" if uf.id else "ایجاد کاربر"}}</h2>
{% if profiles %}<form method="post">{{hidden("save_user")}}<input type="hidden" name="id" value="{{uf.id or ''}}">
<label>نام کاربر<input required name="name" maxlength="64" value="{{uf.name or ''}}"></label>
<label>پروفایل اتصال<select name="connection_id" required>{{profile_choices(uf.connection_id)}}</select></label>
<button>ذخیره کاربر</button> {% if uf.id %}<a href="/admin/manage/users">انصراف</a>{% endif %}</form>
{% else %}<p>ابتدا پروفایل اتصال بسازید.</p>{% endif %}</section>
</div>
<section><h2>پروفایل‌های اتصال</h2><div class="table-wrap"><table><tr><th>نام</th><th>پروتکل</th><th>پورت</th><th>عملیات</th></tr>
{% for p in profiles %}<tr><td>{{p.name}}</td><td>{{p.protocol|upper}}</td><td>{{p.port}}</td><td class="actions"><a href="?profile={{p.id}}">ویرایش</a><form method="post">{{hidden("delete_profile")}}<input type="hidden" name="id" value="{{p.id}}"><button class="danger">حذف</button></form></td></tr>{% endfor %}</table></div>{% if not profiles %}<div class="empty">پروفایلی ثبت نشده است.</div>{% endif %}</section>
<section><h2>کاربران</h2><div class="table-wrap"><table><tr><th>نام</th><th>پروفایل</th><th>عملیات</th></tr>
{% for u in users %}<tr><td>{{u.name}}</td><td>{{u.profile_name}}</td><td class="actions"><a href="?user={{u.id}}">ویرایش</a><form method="post">{{hidden("delete_user")}}<input type="hidden" name="id" value="{{u.id}}"><button class="danger">حذف</button></form></td></tr>{% endfor %}</table></div>{% if not users %}<div class="empty">کاربری ثبت نشده است.</div>{% endif %}</section>
{% elif tab=="tunnels" %}
<section><h2>ایجاد تانل بین دو سرور</h2>
<form method="get"><label>نوع تانل<select name="kind" onchange="this.form.submit()"><option value="paqet" {% if kind=="paqet" %}selected{% endif %}>Paqet</option><option value="backhaul" {% if kind=="backhaul" %}selected{% endif %}>Backhaul</option><option value="wireguard" {% if kind=="wireguard" %}selected{% endif %}>WireGuard</option></select></label><noscript><button>انتخاب</button></noscript></form>
{% if kind=="wireguard" %}<a class="button" href="/admin/tunnels">ساخت تانل WireGuard و کانفیگ دو طرف</a>
{% else %}
<form method="post">{{hidden("create_tunnel")}}<input type="hidden" name="kind" value="{{kind}}">
<label>نام تانل<input name="name" required placeholder="Iran-Germany"></label>
<p class="hint">نقش Server و Client را بر اساس موتور انتخاب کنید؛ لزوماً سرور همان کشور مقصد نیست.</p>
<div class="cols">
<label>آدرس قابل دسترس Server<input name="server_host" required dir="ltr" placeholder="Public IP / DNS"></label>
<label>پورت ارتباط Server<input type="number" min="1" max="65535" name="server_port" required></label>
<label>IP محلی سمت Server<input name="server_ip" required dir="ltr"></label>
{% if kind=="paqet" %}<label>IP محلی سمت Client<input name="client_ip" required dir="ltr"></label>
<label>Interface سمت Server<input name="server_nic" required dir="ltr" placeholder="eth0"></label>
<label>Interface سمت Client<input name="client_nic" required dir="ltr" placeholder="eth0"></label>
<label>Gateway MAC سمت Server<input name="server_mac" required dir="ltr"></label>
<label>Gateway MAC سمت Client<input name="client_mac" required dir="ltr"></label>
<label>SOCKS محلی (اختیاری)<input type="number" name="socks_port" min="1" max="65535" placeholder="1080"></label>
<label>تعداد Connection<input type="number" name="connections" min="1" max="256" value="1"></label>
<label>KCP Mode<select name="mode">{% for v in ("normal","fast","fast2","fast3") %}<option {% if v=="fast" %}selected{% endif %}>{{v}}</option>{% endfor %}</select></label>
{% else %}<label>Transport<select name="backhaul_transport">{% for v in ("tcp","tcpmux","ws","wsmux") %}<option>{{v}}</option>{% endfor %}</select></label>{% endif %}
<label>کلید مشترک<input type="password" name="token" minlength="12" maxlength="128" required autocomplete="new-password"></label>
</div>
<label>Port Forward (هر خط: پورت محلی=آدرس مقصد:پورت مقصد)</label><textarea name="forwards" placeholder="8443=127.0.0.1:443"></textarea>
<p class="hint">Paqet: امکان چند Port Forward یا SOCKS، یا هر دو. فایل‌های بومی هر دو سمت در فضای داده ذخیره می‌شوند. موتور هنوز از این صفحه اجرا نمی‌شود.</p>
<button>ساخت فایل‌های تانل</button></form>
{% endif %}</section>
<section><h2>تانل‌های ثبت‌شده</h2>{% for t in tunnels %}<div class="actions" style="margin:10px 0"><strong>{{t.name}}</strong><span>{{t.kind|upper}}</span>{% for f in t.files %}<a class="button secondary" href="/admin/manage/tunnels/{{t.id}}/{{f}}">{{f}}</a>{% endfor %}</div>{% endfor %}{% if not tunnels %}<div class="empty">هنوز فایلی ایجاد نشده است.</div>{% endif %}
<p class="hint">ایجاد فایل به معنی برقراری تانل نیست. اجرای موتور و پیش‌نیازهای هر سیستم باید جداگانه تست شود.</p></section>
{% elif tab=="outputs" %}
<section><h2>{{"ویرایش خروجی" if of.id else "افزودن خروجی"}}</h2>
<form method="post">{{hidden("save_output")}}<input type="hidden" name="id" value="{{of.id or ''}}">
<label>لینک کانفیگ مقصد<textarea required name="raw" placeholder="vless://... یا vmess://...">{{of.raw or ''}}</textarea></label>
<button class="secondary" name="preview" value="1" formnovalidate>خواندن اطلاعات کانفیگ</button>
<label>نام خروجی<input name="name" maxlength="64" value="{{of.name or ''}}"></label>
<div class="cols"><label>آدرس مقصد (قابل تغییر)<input dir="ltr" name="address" value="{{of.address or ''}}" placeholder="127.0.0.1 / Tunnel IP"></label>
<label>پورت مقصد<input type="number" min="1" max="65535" name="port" value="{{of.port or ''}}"></label></div>
<label>SNI / Server Name<input dir="ltr" name="sni" value="{{of.sni or ''}}"></label>
<p class="hint">آدرس و پورت واقعی اتصال را می‌توان تغییر داد؛ هویت TLS/SNI و کلیدهای اصلی کانفیگ حفظ می‌شوند. پروتکل: {{of.protocol or 'پس از خواندن لینک'}}.</p>
<button>ذخیره خروجی</button> {% if of.id %}<a href="/admin/manage/outputs">انصراف</a>{% endif %}</form></section>
<section><h2>خروجی‌ها</h2><div class="table-wrap"><table><tr><th>نام</th><th>مقصد</th><th>پروتکل</th><th>عملیات</th></tr>
{% for o in outbounds %}<tr><td>{{o.name}}</td><td dir="ltr">{{o.address}}:{{o.port}}</td><td>{{o.protocol|upper}}</td><td class="actions">
{% if o.engine!="paqet" %}<a href="?output={{o.id}}">ویرایش</a>{% else %}<a href="/admin/paqet">ویرایش Paqet</a>{% endif %}
<form method="post">{{hidden("probe")}}<input type="hidden" name="id" value="{{o.id}}"><button class="secondary" {% if not runtime.running %}disabled{% endif %}>تست مسیر خروجی</button></form></td></tr>{% endfor %}</table></div>
<p class="hint">تست مسیر، درخواست HTTPS واقعی از SOCKS همان خروجی و اندازه‌گیری زمان پاسخ است؛ ICMP Ping نیست. ترافیک و سرعت تا اتصال ابزار اندازه‌گیری نمایش داده نمی‌شوند.</p>
<a class="button secondary" href="/admin/xray">اجرای Xray و تست خروجی‌ها</a></section>
{% elif tab=="routing" %}
<section><h2>انتخاب مسیر خروجی</h2>
<form method="post">{{hidden("route")}}<label>کاربر یا پروفایل<select name="source" required>
<optgroup label="پروفایل‌های اتصال">{% for p in profiles %}<option value="profile:{{p.id}}">{{p.name}}</option>{% endfor %}</optgroup>
<optgroup label="کاربران">{% for u in users %}<option value="user:{{u.id}}">{{u.name}} · {{u.profile_name}}</option>{% endfor %}</optgroup>
</select></label><label>خروجی<select name="output">{{output_choices(None)}}</select></label>
<button {% if not profiles %}disabled{% endif %}>ذخیره مسیر</button></form>
<p class="hint">مسیر اختصاصی کاربر بر مسیر پیش‌فرض پروفایل اولویت دارد. در Xray از inboundTag، user و outboundTag استفاده می‌شود.</p></section>
<section><h2>مسیرهای ثبت‌شده</h2><table><tr><th>ورودی</th><th>خروجی</th></tr>
{% for p in profiles %}<tr><td>{{p.name}} (پروفایل)</td><td>{{outnames.get(p.output_id,"مسدود")}}</td></tr>{% endfor %}
{% for u in users %}<tr><td>{{u.name}} (کاربر)</td><td>{{outnames.get(u.output_id,"پیروی از پروفایل")}}</td></tr>{% endfor %}</table>
<form method="post" style="margin-top:15px">{{hidden("export_xray")}}<button>ساخت و دریافت config.json برای Xray</button></form>
<p class="hint">فایل شامل Inbound، کاربر، Outbound و Routing است. تولید فایل هنوز به معنی فعال شدن مسیر نیست؛ WireGuard/OpenVPN به Adapter جداگانه نیاز دارند.</p></section>
{% endif %}
</main><script>for(const a of document.querySelectorAll('.ems-nav a')){if(a.pathname===location.pathname)a.classList.add('active')}</script></html>"""
TITLES={"users":"کاربران","tunnels":"تانل‌ها","outputs":"خروجی‌ها","routing":"مسیریابی"}

def register(app, main):
    def authorized():
        if main.needs_password_change():
            return main.setup_page()
        if not main.admin_ok():
            return main.challenge()
        return None

    def show(tab, notice="", error=False, override=None, status=200):
        ps=model.profiles(main.DATA)
        us=model.users(main.DATA)
        obs=outputs.listing(main.DATA)
        protocol=request.args.get("protocol","vless")
        if protocol not in model.PROTOCOLS:
            protocol="vless"
        pf={"protocol":protocol}
        uf={}
        of={}
        if tab=="users" and request.args.get("profile"):
            pf=model.profile_detail(main.DATA,int(request.args["profile"]))
        if tab=="users" and request.args.get("user"):
            uf=model.user_detail(main.DATA,int(request.args["user"]))
        if tab=="outputs" and request.args.get("output"):
            of=outputs.detail(main.DATA,int(request.args["output"]))
        if override is not None:
            of=override
        kind=request.args.get("kind","paqet")
        if kind not in ("paqet","backhaul","wireguard"):
            kind="paqet"
        return render_template_string(PAGE,tab=tab,titles=TITLES,csrf=main.CSRF,
             profiles=ps,users=us,outbounds=obs,outnames={o["id"]:o["name"] for o in obs},
             protocols=model.PROTOCOLS,pf=pf,uf=uf,of=of,kind=kind,
             tunnels=native.listing(main.DATA),runtime=core.status(main.DATA),
             notice=notice,error=error),status

    @app.route("/admin/manage/<tab>",methods=["GET","POST"])
    def simple_manage(tab):
        if tab not in TITLES:
            abort(404)
        denied=authorized()
        if denied is not None:
            return denied
        if request.method=="GET":
            try:
                return show(tab)
            except (ValueError,LookupError):
                abort(404)
        if not hmac.compare_digest(request.form.get("csrf",""),main.CSRF):
            abort(403)
        f=request.form
        action=f.get("action")
        try:
            if tab=="users" and action=="save_profile":
                model.save_profile(main.DATA,f,int(f["id"]) if f.get("id") else None)
            elif tab=="users" and action=="save_user":
                model.save_user(main.DATA,f,int(f["id"]) if f.get("id") else None)
            elif tab=="users" and action in ("delete_profile","delete_user"):
                model.remove(main.DATA,action.split("_")[1],int(f["id"]))
            elif tab=="tunnels" and action=="create_tunnel":
                native.create(main.DATA,f)
            elif tab=="outputs" and action=="save_output":
                raw=f.get("raw","").strip()
                item=outputs.parse_share(raw)
                original=item["address"]
                item.update(raw=raw,id=int(f["id"]) if f.get("id") else None,
                            name=f.get("name","").strip() or item.get("remark") or original)
                item["name"]=item["name"][:64]
                if f.get("preview"):
                    item["sni"]=item.get("sni") or original
                    return show(tab,"اطلاعات خوانده شد؛ آدرس و پورت را ویرایش و ذخیره کنید.",override=item)
                item["address"]=f.get("address","").strip() or original
                item["port"]=f.get("port","").strip() or item["port"]
                item["sni"]=f.get("sni","").strip() or item.get("sni") or original
                if item["id"]:
                    old=outputs.detail(main.DATA,item["id"])
                    if old["engine"]=="paqet":
                        raise ValueError("خروجی Paqet را در فرم خود آن ویرایش کنید.")
                    item.update(ingress_label=old["ingress_label"],output_label=old["output_label"])
                    outputs.update(main.DATA,item["id"],item)
                else:
                    outputs.save(main.DATA,item)
            elif tab=="outputs" and action=="probe":
                start=time.monotonic()
                r=core.probe(main.DATA,int(f["id"]))
                if not r.get("success"):
                    return show(tab,"آزمایش خروجی ناموفق بود.",True,status=502)
                return show(tab,f"IP خروجی واقعی: {r['exit_ip']}؛ زمان پاسخ HTTPS: {(time.monotonic()-start)*1000:.0f} ms")
            elif tab=="routing" and action=="route":
                scope,id=f["source"].split(":",1)
                model.assign_output(main.DATA,scope,int(id),f.get("output"))
            elif tab=="routing" and action=="export_xray":
                cfg=model.compile_xray(main.DATA)
                return Response(json.dumps(cfg,ensure_ascii=False,indent=2),mimetype="application/json",
                    headers={"Content-Disposition":"attachment; filename=config.json"})
            else:
                abort(400)
        except sqlite3.IntegrityError:
            return show(tab,"نام یا پورت تکراری است، یا رکورد هنوز وابستگی دارد.",True,status=400)
        except (ValueError,LookupError,TypeError,KeyError,RuntimeError,OSError) as exc:
            # Never include imported credentials, JSON text or filesystem paths in a response.
            return show(tab,"اطلاعات ناقص/نامعتبر است یا موتور هنوز آماده نیست. مقادیر فرم و وابستگی‌ها را بررسی کنید.",True,status=400)
        suffix="?kind="+f["kind"] if tab=="tunnels" else ""
        return redirect("/admin/manage/"+tab+suffix,code=303)

    @app.get("/admin/manage/tunnels/<id>/<filename>")
    def simple_tunnel_file(id,filename):
        denied=authorized()
        if denied is not None:
            return denied
        try:
            path=native.file_path(main.DATA,id,filename)
        except LookupError:
            abort(404)
        return send_file(path,as_attachment=True,download_name=filename)
