"""WireGuard MikroTik INBOUND UI: map WG client interface to a proxy outbound.

This UI records configs only; no WireGuard daemon/Xray engine starts here.
"""
import sqlite3
import subprocess
from urllib.parse import urlsplit
from flask import abort, redirect, render_template_string, request, Response

import wg_inbounds as store
import proxy_profiles
from proxy_web import CSS

PAGE="""<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ورودی WireGuard از MikroTik | EMS Tunnel</title>""" + CSS + """
<div class="shell">
<header><div><div class="logo">EMSebi · Tunnel Manager</div>
<div class="sub">ورودی‌های WireGuard از MikroTik → خروجی‌های Proxy</div></div>
<div class="sub">ثبت و طراحی · اتصال واقعی در مرحله تست هسته</div></header>
<nav class="nav"><a href="/admin/profiles">خروجی‌های VLESS / VMess</a>
<a class="active" href="/admin/wg-inbounds">ورودی WireGuard</a>
<a href="/admin/inputs">نشانه‌های دیگر ورودی</a><a href="/admin/paqet">خروجی Paqet</a></nav>
<h1>ورودی‌های WireGuard</h1>
<p class="muted">همان سناریوی تست‌شده x-ui: MikroTik با WireGuard به کانتینر وارد می‌شود؛
هر ورودی به یک پروفایل خروجی مثل Germany یا Tunnel 1 وصل می‌شود.</p>
<div class="grid">
<div class="kpi"><span>ورودی‌های WireGuard</span><b>{{count}}</b></div>
<div class="kpi"><span>ورودی‌های دارای خروجی</span><b>{{mapped}}</b></div>
<div class="kpi"><span>خروجی‌های Proxy</span><b>{{profiles|length}}</b></div>
<div class="kpi"><span>ارتباط فعال تأییدشده</span><b>—</b></div>
</div>
{% if notice %}<section class="panel" style="margin-top:12px"><p role="alert">{{notice}}</p></section>{% endif %}
<div class="layout">
<section class="panel"><h2>ورودی‌ها و خروجی انتخاب‌شده</h2>
<div class="note">نمونه: <b>WG-MikroTik-1 → VLESS-Germany</b> و
<b>WG-MikroTik-2 → VMess-Tunnel2</b>. هر ورودی شناسه مستقل
<code>wg-in-ID</code> دارد؛ روتر وظیفه انتخاب ترافیک کاربران را حفظ می‌کند.</div>
<div class="scroll"><table><thead><tr>
<th>ورودی</th><th>سرور کانتینر</th><th>IP تانل</th><th>خروجی</th><th>وضعیت</th><th>عملیات</th>
</tr></thead><tbody>
{% for t in items %}
<tr><td><strong>{{t.name}}</strong><div class="sub" dir="ltr">wg-in-{{t.id}}</div></td>
<td dir="ltr">{{t.endpoint_host}}:{{t.listen_port}}/UDP</td>
<td dir="ltr">{{t.server_address}} ↔ {{t.client_address}}</td>
<td>{% if t.outbound_name %}<strong>{{t.outbound_name}}</strong>
<div class="sub">{{t.outbound_protocol|upper}} / {{t.outbound_engine}}</div>
{% else %}<span class="warn">خروجی تعیین نشده</span>{% endif %}</td>
<td><span class="pill">ذخیره شده، تست نشده</span></td>
<td><div class="actions">
<a class="button secondary" href="/admin/wg-inbounds/{{t.id}}/export">خروجی MikroTik .rsc</a>
<a class="button secondary" href="/admin/wg-inbounds/{{t.id}}/edit">ویرایش</a>
<form method="post" action="/admin/wg-inbounds/{{t.id}}/delete" onsubmit="return confirm('حذف این ورودی و کلیدهای آن؟')">
<input type="hidden" name="csrf" value="{{csrf}}">
<button class="danger" type="submit">حذف</button></form></div></td></tr>
{% endfor %}
</tbody></table></div>
{% if not items %}<p class="muted">برای تعریف نخستین ورودی، فرم سمت دیگر را کامل کن.</p>{% endif %}
</section>
<section class="panel" id="create"><h2>{{'ویرایش ورودی WireGuard' if editing else 'ساخت ورودی WireGuard'}}</h2>
<form method="post" action="{{submit_url}}">
<input type="hidden" name="csrf" value="{{csrf}}">
<label>نام ورودی<input name="name" required maxlength="31"
placeholder="WG-MikroTik-1" value="{{form.name}}"></label>
<div class="fields">
<label>آدرس دسترسی MikroTik به کانتینر
<input name="endpoint_host" dir="ltr" required placeholder="10.1.1.5" value="{{form.endpoint_host}}"></label>
<label>پورت UDP ورودی
<input name="listen_port" type="number" min="1" max="65535" required value="{{form.listen_port}}"></label>
<label>IP سمت کانتینر / Subnet
<input name="server_address" dir="ltr" required placeholder="10.230.1.1/30" value="{{form.server_address}}"></label>
<label>IP سمت MikroTik / Subnet
<input name="client_address" dir="ltr" required placeholder="10.230.1.2/30" value="{{form.client_address}}"></label>
</div>
<label>خروجی این ورودی (VLESS / VMess / سایر)
<select name="outbound_profile_id">
<option value="">— فعلاً انتخاب نشده —</option>
{% for p in profiles %}
<option value="{{p.id}}" {% if form.outbound_profile_id|string == p.id|string %}selected{% endif %}>
{{p.name}} · {{p.protocol|upper}} / {{p.engine}}
</option>{% endfor %}
</select></label>
{% if not profiles %}<p class="warn">ابتدا یک پروفایل خروجی در
<a href="/admin/profiles">بخش خروجی‌ها</a> ایجاد کن.</p>{% endif %}
<label><input name="enabled" type="checkbox" value="1"
{% if form.enabled %}checked{% endif %} style="width:auto;margin:0 6px">
فعال در طراحی (اجرای موتور را شروع نمی‌کند)</label>
<label>توضیحات<input name="note" maxlength="256" value="{{form.note}}"></label>
<div class="actions"><button type="submit">ذخیره ورودی</button>
{% if editing %}<a class="button secondary" href="/admin/wg-inbounds">انصراف</a>{% endif %}
</div></form>
<p class="muted">در ساخت اولیه، کلیدهای هر دو سمت ایجاد و محرمانه ذخیره می‌شوند.
فایل خروجی MikroTik دارای کلید خصوصی است و فقط مدیر باید آن را دریافت کند.</p>
</section>
</div>
<section class="panel"><h2>نمودار مسیر پیشنهادی</h2>
<div class="note">MikroTik / WireGuard Client ← کانتینر WireGuard Inbound ←
Routing Rule → Xray یا sing-box Outbound → مقصد خارجی</div>
<p class="muted">این صفحه صرفاً ساخت و ذخیره اطلاعات است. تا زمان یکپارچه‌سازی هسته،
هیچ WireGuard Inbound فعال نشده، خروجی پروکسی اجرا نشده و عدد Ping یا سرعت نمایش داده نمی‌شود.</p>
</section>
</div>"""


def register(app, main):
    def auth():
        if main.needs_password_change():
            return main.setup_page()
        if not main.admin_ok():
            return main.challenge()
        return None

    def csrf():
        if not main.hmac.compare_digest(request.form.get("csrf",""),main.CSRF):
            abort(403)

    def form_values():
        names=("name","endpoint_host","listen_port","server_address",
               "client_address","outbound_profile_id","note")
        values={x:request.form.get(x,"").strip() for x in names}
        values["enabled"]="1" if request.form.get("enabled")=="1" else "0"
        return values

    def view(message="",editing=None,values=None,status=200):
        items=store.listing(main.DATA)
        profiles=proxy_profiles.listing(main.DATA)
        slot = (max([x["id"] for x in items], default=0) + 1)
        default_host = urlsplit(main.PUBLIC_URL).hostname or ""
        form=dict(name="",endpoint_host=default_host,listen_port=str(51830 + slot - 1),
                  server_address=f"10.230.{slot}.1/30",client_address=f"10.230.{slot}.2/30",
                  outbound_profile_id="",enabled=1,note="")
        if values:
            form.update(values)
        return render_template_string(PAGE,items=items,profiles=profiles,
           count=len(items),mapped=sum(1 for x in items if x["outbound_profile_id"]),
           form=form,csrf=main.CSRF,notice=message,editing=editing,
           submit_url="/admin/wg-inbounds" if editing is None
                 else f"/admin/wg-inbounds/{editing}/edit"),status

    @app.get("/admin/wg-inbounds")
    def wg_inbound_index():
        denial=auth()
        return denial if denial is not None else view()

    @app.post("/admin/wg-inbounds")
    def wg_inbound_create():
        denial=auth()
        if denial is not None:return denial
        csrf()
        values=form_values()
        try:
            store.create(main.DATA,values)
            return redirect("/admin/wg-inbounds",303)
        except (ValueError,TypeError,LookupError,sqlite3.IntegrityError,
                OSError,subprocess.SubprocessError) as err:
            return view("ایجاد ورودی ناموفق: "+str(err),values=values,status=400)

    @app.route("/admin/wg-inbounds/<int:id>/edit",methods=["GET","POST"])
    def wg_inbound_edit(id):
        denial=auth()
        if denial is not None:return denial
        try:
            old=store.detail(main.DATA,id)
        except LookupError:
            abort(404)
        if request.method=="GET":
            return view(editing=id,values=old)
        csrf()
        values=form_values()
        try:
            store.update(main.DATA,id,values)
            return redirect("/admin/wg-inbounds",303)
        except (ValueError,TypeError,LookupError,sqlite3.IntegrityError) as err:
            return view("ویرایش ناموفق: "+str(err),editing=id,values=values,status=400)

    @app.post("/admin/wg-inbounds/<int:id>/delete")
    def wg_inbound_delete(id):
        denial=auth()
        if denial is not None:return denial
        csrf()
        store.delete(main.DATA,id)
        return redirect("/admin/wg-inbounds",303)

    @app.get("/admin/wg-inbounds/<int:id>/export")
    def wg_inbound_export(id):
        denial=auth()
        if denial is not None:return denial
        try:
            content=store.routeros_script(main.DATA,id)
        except LookupError:
            abort(404)
        return Response(content,mimetype="text/plain",
            headers={"Cache-Control":"no-store",
              "Content-Disposition":f'attachment; filename="EMS-MikroTik-WG-{id}.rsc"'})
