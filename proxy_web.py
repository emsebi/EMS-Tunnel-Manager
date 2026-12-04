"""Profile management UI only. Runtime engines are deliberately NOT started here."""
import html
import json
from urllib.parse import quote
import topology_web
from flask import abort, redirect, render_template_string, request
import proxy_profiles as store
import ingress_routes as ingress

CSS = """
<style>
:root{color-scheme:dark;font-family:Inter,system-ui,Arial,sans-serif}
*{box-sizing:border-box}body{margin:0;background:#0d1421;color:#e8eefb}
a{color:#8bbdff;text-decoration:none}.shell{max-width:1280px;margin:auto;padding:20px}
header{display:flex;justify-content:space-between;align-items:center;gap:12px;
border-bottom:1px solid #2a3851;padding-bottom:15px;flex-wrap:wrap}
.logo{font-size:21px;font-weight:800}.sub{color:#9baac1;font-size:13px}
.nav{display:flex;flex-wrap:wrap;gap:8px;margin:17px 0}
.nav a{padding:9px 13px;border:1px solid #33425b;border-radius:10px;background:#172236}
.nav a.active{background:#234a78;border-color:#487bab}
.ems-nav{display:flex;flex-wrap:wrap;gap:7px;background:#14253e;padding:12px 13px;border-radius:12px;margin:13px 0}
.ems-nav a{display:inline-block;padding:9px 12px;border:1px solid #33425b;border-radius:9px;color:#dce9ff;text-decoration:none;font-size:13px}
.ems-nav a:hover{background:#234a78}
.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}
.kpi,.panel{background:#172337;border:1px solid #334158;border-radius:15px;padding:17px}
.kpi b{display:block;font-size:23px;margin-top:8px}.kpi span{font-size:12px;color:#a8b7cb}
.layout{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(320px,1fr);gap:14px;margin-top:15px}
h1{font-size:23px;margin:20px 0 7px}h2{font-size:17px;margin:0 0 14px}
small,.muted{color:#a7b6cc}label{display:block;color:#cad7ec;font-size:13px;margin:10px 0}
input,textarea,select{width:100%;margin-top:5px;border:1px solid #465774;
background:#111c2c;color:#f5f7fb;padding:10px;border-radius:9px;font:inherit}
textarea{min-height:110px;resize:vertical;font:12px ui-monospace,monospace}
button,.button{border:0;border-radius:9px;padding:10px 13px;font:inherit;font-weight:600;
background:#4897eb;color:#061a30;cursor:pointer;display:inline-block}
button.secondary,.button.secondary{background:#293c55;color:#dce7f9}
button.danger{background:#613041;color:#fff}.actions{display:flex;flex-wrap:wrap;gap:8px}
.fields{display:grid;grid-template-columns:1fr 1fr;gap:0 12px}
table{width:100%;border-collapse:collapse}th,td{padding:12px 8px;text-align:left;
border-bottom:1px solid #30415b;font-size:13px}th{color:#aabbd2}
.pill{display:inline-block;padding:4px 8px;border-radius:8px;background:#2c3b51;color:#cddced;font-size:12px}
.warn{color:#f3d09b}.note{border-left:3px solid #6584ae;padding:10px;background:#202e43;font-size:13px;line-height:1.55}
section{min-width:0}.scroll{overflow-x:auto}.panel+ .panel{margin-top:13px}
@media(max-width:900px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.layout{grid-template-columns:1fr}}
@media(max-width:550px){.fields{grid-template-columns:1fr}.grid{grid-template-columns:1fr 1fr}
.shell{padding:12px}th,td{font-size:12px}}
</style>
"""
PAGE = """<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>EMS Tunnel Manager</title>
""" + CSS + """
<div class="shell">
<header><div><div class="logo">EMSebi · Tunnel Manager</div>
<div class="sub">مدیریت پروفایل‌ها، هسته‌ها و مسیرها | Admin Panel</div></div>
<div class="sub">نسخه نمای پنل · بدون اتصال به موتور """ + topology_web.NAV + """روجی Paqet</a></nav>
<h1>مدیریت تانل‌ها و خروجی‌ها</h1>
<p class="muted">تمام تصمیم‌های کاربر و Address List در MikroTik می‌ماند؛ اینجا فقط پروفایل موتورهای تانل را ثبت می‌کنیم.</p>
<div class="grid">
<div class="kpi"><span>پروفایل‌های ذخیره‌شده</span><b>{{count}}</b></div>
<div class="kpi"><span>هسته‌ها</span><b>{{engines}}</b></div>
<div class="kpi"><span>ورودی‌های نگاشت‌شده</span><b>{{routes}}</b></div>
<div class="kpi"><span>اتصال فعال تأییدشده</span><b>—</b></div>
</div>
{% if notice %}<section class="panel" style="margin-top:14px"><strong>{{notice}}</strong></section>{% endif %}
<div class="layout">
<section class="panel"><h2>پروفایل‌های ثبت‌شده</h2>
<div class="scroll"><table><thead><tr><th>نام / نوع</th><th>سرور مقصد</th><th>مسیر</th><th>وضعیت</th><th>عملیات</th></tr></thead><tbody>
{% for p in items %}<tr><td><strong>{{p.name}}</strong><div class="sub">{{p.protocol|upper}} · {{p.engine}} · {{p.security}}</div></td>
<td dir="ltr">{{p.address}}:{{p.port}}</td>
<td>{{p.output_label}}<div class="sub">{{p.ingress_label}}</div></td>
<td><span class="pill">ثبت‌شده · تست نشده</span></td>
<td><div class="actions">{% if p.engine=="paqet" %}<a class="button secondary" href="/admin/paqet">تنظیم Paqet</a>
{% else %}<a class="button secondary" href="/admin/profiles/{{p.id}}/edit">ویرایش</a>
<form method="post" action="/admin/profiles/{{p.id}}/delete" onsubmit="return confirm('حذف این پروفایل؟')">
<input type="hidden" name="csrf" value="{{csrf}}">
<button class="danger" type="submit">حذف</button></form>{% endif %}<button type="button" class="secondary" disabled title="تا اتصال موتور واقعی">تست لینک (بعداً)</button></div></td></tr>
{% endfor %}
</tbody></table></div>{% if not items %}<p class="muted">هنوز پروفایلی ثبت نشده است. از فرم کناری اولین لینک را وارد کن.</p>{% endif %}
</section>
<section class="panel" id="add"><h2>{{'ویرایش پروفایل' if editing else 'ساخت / وارد کردن پروفایل'}}</h2>
<form method="post" action="{{submit_url}}">
<input type="hidden" name="csrf" value="{{csrf}}">
<label>لینک اشتراک یا کانفیگ JSON خام (اختیاری)
<textarea name="raw" placeholder="vless://...  |  vmess://...  |  {...}">{{form.raw}}</textarea></label>
<div class="note">برای VLESS/VMess لینک را وارد کن؛ در ثبت، اطلاعات عمومی آن خوانده می‌شود. کلیدها و جزئیات کامل لینک داخل فضای ذخیره‌سازی محلی حفظ می‌شوند. اجرای موتور در مرحله بعد فعال می‌شود.</div>
<div class="fields">
<label>نام پروفایل (برای لینک، اختیاری)<input name="name" maxlength="64" value="{{form.name}}" placeholder="Germany-01"></label>
<label>هسته<select name="engine">{% for val in engines_list %}<option value="{{val}}" {% if form.engine==val %}selected{% endif %}>{{val}}</option>{% endfor %}</select></label>
<label>پروتکل<select name="protocol">{% for val in protocols %}<option value="{{val}}" {% if form.protocol==val %}selected{% endif %}>{{val|upper}}</option>{% endfor %}</select></label>
<label>امنیت / Encryption<select name="security">{% for val in securities %}<option value="{{val}}" {% if form.security==val %}selected{% endif %}>{{val}}</option>{% endfor %}</select></label>
<label>نوع Transport<select name="transport">{% for val in transports %}<option value="{{val}}" {% if form.transport==val %}selected{% endif %}>{{val}}</option>{% endfor %}</select></label>
<label>آدرس سرور مقصد<input name="address" dir="ltr" value="{{form.address}}" placeholder="server.example.com"></label>
<label>پورت سرور<input name="port" type="number" min="1" max="65535" value="{{form.port}}"></label>
<label>SNI / Server Name<input name="sni" dir="ltr" value="{{form.sni}}"></label>
<label>برچسب ورودی پیش‌فرض (اختیاری)<input name="ingress_label" value="{{form.ingress_label}}" placeholder="VETH / DSCP / SNAT"></label>
<label>نام خروجی / Route<input name="output_label" value="{{form.output_label}}" placeholder="Tunnel-01"></label>
</div>
<label>توضیحات<input name="remark" value="{{form.remark}}" maxlength="256"></label>
<div class="actions"><button type="submit">ذخیره پروفایل</button>
{% if editing %}<a class="button secondary" href="/admin/profiles">انصراف</a>{% endif %}</div></form>
</section>
</div>
<div class="layout">
<section class="panel" id="routing"><h2>مدیریت مسیرهای ورودی → خروجی</h2>
<p class="muted">برای هر ورودی یک شناسه SNAT/DSCP/Address List انتخاب و آن را به یکی از پروفایل‌های خروجی متصل کن. چند ورودی می‌توانند خروجی یکسانی داشته باشند.</p>
<div class="note">ثبت این نگاشت‌ها هنوز ترافیک را تغییر نمی‌دهد؛ فعال‌سازی موتور و قوانین MikroTik در مرحله تست فنی است.</div>
<p><a class="button" href="/admin/inputs">تعریف و مدیریت ورودی‌ها</a></p>
<div class="scroll"><table><tr><th>ورودی</th><th>شناسه</th><th>خروجی</th></tr>
{% for r in input_routes %}<tr><td>{{r.name}}</td><td dir="ltr">{{r.marker_value}}</td>
<td>{{r.output_name or 'انتخاب نشده'}}</td></tr>{% endfor %}
</table></div></section>
<section class="panel" id="diagnostics"><h2>تست لینک و پهنای باند</h2>
<div class="actions"><button type="button" disabled>تست Ping</button><button type="button" disabled>تست سرعت (Mbps)</button><button type="button" disabled>بررسی IP خروجی</button></div><p class="warn">منتظر اتصال موتور واقعی</p>
<p class="muted">در نسخه رابط کاربری، Ping واقعی تونل، Handshake، IP خروجی و Mbps اندازه‌گیری یا شبیه‌سازی نمی‌شوند. بعداً در همین قسمت دکمه تست هر پروفایل و نتایج واقعی نمایش داده می‌شود.</p>
</section>
</div></div>
"""


def register(app, main):
    def authorized():
        if main.needs_password_change():
            return main.setup_page()
        if not main.admin_ok():
            return main.challenge()
        return None

    def checked():
        if not main.hmac.compare_digest(request.form.get("csrf", ""), main.CSRF):
            abort(403)

    def form_from_request():
        fields = ("name","engine","protocol","transport","security","address",
                  "port","sni","remark","raw","ingress_label","output_label")
        vals = {key: request.form.get(key, "").strip() for key in fields}
        if vals["raw"]:
            parsed = store.parse_share(vals["raw"])
            for key in ("engine","protocol","transport","security","address","port","sni"):
                if parsed.get(key) not in (None, ""):
                    vals[key] = parsed[key]
            if not vals["name"]:
                vals["name"] = (parsed.get("remark") or parsed.get("address") or "Imported profile")[:64]
        return vals

    def show(notice="", editing=None, values=None, status=200):
        items = store.listing(main.DATA)
        mapped = ingress.listing(main.DATA)
        form = dict(name="", engine="xray", protocol="vless", security="reality",
                    transport="tcp", address="", port="", sni="",
                    raw="", remark="", ingress_label="MikroTik VETH",
                    output_label="Not assigned")
        if values:
            form.update(values)
        engines = len({p["engine"] for p in items})
        routes = sum(1 for r in mapped if r["profile_id"] is not None)
        return render_template_string(PAGE, count=len(items), engines=engines,
                  routes=routes, items=items, input_routes=mapped, form=form, csrf=main.CSRF,
                  engines_list=store.ENGINES, protocols=store.PROTOCOLS,
                  transports=store.TRANSPORTS, securities=store.SECURITIES,
                  notice=notice, editing=editing,
                  submit_url="/admin/profiles" if not editing
                  else "/admin/profiles/"+str(editing)+"/edit"), status

    @app.get("/admin/profiles")
    def profiles_page():
        denied = authorized()
        return denied if denied is not None else show()

    @app.post("/admin/profiles")
    def add_profile():
        denied = authorized()
        if denied is not None: return denied
        checked()
        try:
            values = form_from_request()
            store.save(main.DATA, values)
            return redirect("/admin/profiles", code=303)
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as err:
            return show("خطا در اطلاعات: "+str(err), values=request.form.to_dict(), status=400)

    @app.route("/admin/profiles/<int:profile_id>/edit", methods=["GET","POST"])
    def edit_profile(profile_id):
        denied = authorized()
        if denied is not None: return denied
        try:
            previous=store.detail(main.DATA, profile_id)
            if previous["engine"]=="paqet":
                return redirect("/admin/paqet", code=302)
        except LookupError:
            abort(404)
        if request.method=="GET":
            return show(editing=profile_id, values=previous)
        checked()
        try:
            values=form_from_request()
            store.update(main.DATA, profile_id, values)
            return redirect("/admin/profiles", code=303)
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as err:
            return show("خطا در اطلاعات: "+str(err), editing=profile_id,
                        values=request.form.to_dict(), status=400)

    @app.post("/admin/profiles/<int:profile_id>/delete")
    def delete_profile(profile_id):
        denied=authorized()
        if denied is not None: return denied
        checked()
        try:
            if store.detail(main.DATA, profile_id)["engine"]=="paqet":
                return redirect("/admin/paqet", code=302)
        except LookupError:
            abort(404)
        store.delete(main.DATA, profile_id)
        return redirect("/admin/profiles", code=303)
