"""Persian admin UI for mapping RouterOS input identities to saved proxy outbounds.

All actions persist configuration only; no routing rules or engine lifecycle
changes occur. Real dataplane tests are a separate future milestone.
"""
import sqlite3
from flask import abort, redirect, render_template_string, request
import ingress_routes as routes
import proxy_profiles as profiles
from proxy_web import CSS

PAGE = """<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>EMS · ورودی‌ها و خروجی‌ها</title>
""" + CSS + """
<div class="shell">
<header><div><div class="logo">EMSebi · Tunnel Manager</div>
<div class="sub">نگاشت ورودی به خروجی (Inbound → Outbound)</div></div>
<div class="sub">مرحله طراحی و ثبت اطلاعات · هنوز اعمال Routing انجام نمی‌شود</div></header>
<nav class="nav"><a href="/admin/profiles">پروفایل‌های خروجی</a>
<a class="active" href="/admin/inputs">ورودی‌ها و مسیرها</a>
<a href="/admin/inputs#add">ایجاد ورودی</a><a href="/admin/tunnels">WireGuard (آزمایشی)</a></nav>
<h1>انتخاب خروجی برای هر ورودی</h1>
<p class="muted">هر ورودی یک نشانه مشخص دارد. چند ورودی می‌توانند یک پروفایل خروجی مثل Tunnel 1 یا Germany را انتخاب کنند.</p>
<div class="grid">
<div class="kpi"><span>ورودی‌های تعریف‌شده</span><b>{{count}}</b></div>
<div class="kpi"><span>ورودی‌های فعال در طراحی</span><b>{{enabled_count}}</b></div>
<div class="kpi"><span>پروفایل‌های خروجی</span><b>{{profile_count}}</b></div>
<div class="kpi"><span>مسیرهای عملیاتی تأییدشده</span><b>—</b></div>
</div>
{% if notice %}<section class="panel" style="margin-top:14px"><p role="alert">{{notice}}</p></section>{% endif %}
<div class="layout">
<section class="panel"><h2>جدول مسیرهای ورودی → خروجی</h2>
<div class="note">نمونه: SNAT <b dir="ltr">172.32.1.10</b> → <b>Germany</b> و SNAT
<b dir="ltr">172.32.1.20</b> → <b>Tunnel 1</b>. این صرفاً ثبت انتخاب مدیر است؛
میکروتیک نشان‌گذاری را انجام می‌دهد و هسته آینده مسیر را اجرا می‌کند.</div>
<div class="scroll"><table><thead><tr>
<th>نام ورودی</th><th>نوع نشانه</th><th>مقدار</th><th>خروجی انتخابی</th><th>وضعیت</th><th>عملیات</th>
</tr></thead><tbody>
{% for r in items %}
<tr><td><strong>{{r.name}}</strong></td>
<td>{{marker_names.get(r.marker_type,r.marker_type)}}</td>
<td dir="ltr">{{r.marker_value}}</td>
<td>{% if r.output_name %}<strong>{{r.output_name}}</strong>
<div class="sub">{{r.output_protocol|upper}} · {{r.output_engine}}</div>
{% else %}<span class="warn">خروجی انتخاب نشده</span>{% endif %}</td>
<td><span class="pill">{{'فعال در طراحی' if r.enabled else 'غیرفعال'}}</span>
<div class="sub">اجرا نشده</div></td>
<td><div class="actions">
<a class="button secondary" href="/admin/inputs/{{r.id}}/edit">ویرایش</a>
<form method="post" action="/admin/inputs/{{r.id}}/delete" onsubmit="return confirm('ورودی حذف شود؟')">
<input type="hidden" name="csrf" value="{{csrf}}">
<button class="danger" type="submit">حذف</button></form></div></td></tr>
{% endfor %}
</tbody></table></div>
{% if not items %}<p class="muted">هنوز ورودی‌ای تعریف نشده است.</p>{% endif %}
</section>
<section class="panel" id="add"><h2>{{'ویرایش ورودی' if editing else 'تعریف ورودی جدید'}}</h2>
<form method="post" action="{{submit_url}}">
<input type="hidden" name="csrf" value="{{csrf}}">
<label>نام ورودی (دلخواه، برای مدیریت)
<input name="name" maxlength="64" required placeholder="دفتر مرکزی / گروه اول" value="{{form.name}}"></label>
<label>نوع شناسه ورودی
<select name="marker_type" required>
{% for key,label in marker_names.items() %}<option value="{{key}}" {% if form.marker_type==key %}selected{% endif %}>{{label}}</option>{% endfor %}
</select></label>
<label>مقدار شناسایی ترافیک
<input dir="ltr" name="marker_value" maxlength="80" required
placeholder="172.32.1.10  /  12  /  VPN-GROUP-1" value="{{form.marker_value}}"></label>
<label>ارسال به کدام خروجی / تانل؟
<select name="profile_id"><option value="">— انتخاب نشده —</option>
{% for p in profiles %}<option value="{{p.id}}" {% if form.profile_id|string == p.id|string %}selected{% endif %}>{{p.name}} · {{p.protocol|upper}} / {{p.engine}}</option>{% endfor %}
</select></label>
{% if not profiles %}<p class="warn">ابتدا یک پروفایل خروجی VLESS/VMess ایجاد کن.
<a href="/admin/profiles#add">ایجاد پروفایل</a></p>{% endif %}
<label><input name="enabled" type="checkbox" value="1" {% if form.enabled %}checked{% endif %}
style="width:auto;margin:0 6px">فعال در طراحی</label>
<label>توضیحات
<input name="note" maxlength="256" placeholder="مثلاً کاربران انتخاب‌شده از Address List" value="{{form.note}}"></label>
<div class="actions"><button type="submit">ذخیره مسیر ورودی</button>
{% if editing %}<a class="button secondary" href="/admin/inputs">انصراف</a>{% endif %}</div>
</form>
</section>
</div>
<section class="panel"><h2>روش‌های شناسایی ترافیک در طرح</h2>
<div class="fields">
<div><strong>SNAT IP / DSCP</strong><p class="muted">شناسه‌هایی که در سناریوی MikroTik می‌توان برای هدایت ترافیک آماده کرد.</p></div>
<div><strong>Address List / Routing Mark</strong><p class="muted">نام گروه‌ها و علامت‌های داخل خود MikroTik؛ این نام‌ها به‌تنهایی همراه بسته به Container منتقل نمی‌شوند.</p></div>
<div><strong>Interface / VLAN / Port</strong><p class="muted">برای مسیرهای ورودی آینده، پس از انتخاب ساختار شبکه و Listener واقعی.</p></div>
<div><strong>قانون‌های تکراری</strong><p class="muted">یک شناسه مشخص فقط به یک خروجی نگاشت می‌شود؛ ولی چند شناسه می‌توانند خروجی یکسان داشته باشند.</p></div>
</div>
<div class="note">هیچ NAT، Mangle، Firewall یا Routing فعالی توسط این فرم روی MikroTik یا Linux اعمال نمی‌شود. تست ارتباط واقعی بعد از تکمیل هسته انجام می‌شود.</div>
</section>
</div>"""


def register(app, main):
    def authorized():
        if main.needs_password_change():
            return main.setup_page()
        if not main.admin_ok():
            return main.challenge()
        return None

    def csrf():
        if not main.hmac.compare_digest(request.form.get("csrf", ""), main.CSRF):
            abort(403)

    def form_values():
        fields = ("name", "marker_type", "marker_value", "profile_id", "note")
        vals = {key: request.form.get(key, "").strip() for key in fields}
        vals["enabled"] = "1" if request.form.get("enabled") == "1" else "0"
        return vals

    def show(notice="", editing=None, values=None, status=200):
        items = routes.listing(main.DATA)
        outbounds = profiles.listing(main.DATA)
        form = dict(name="", marker_type="snat_ip", marker_value="",
                    profile_id="", note="", enabled=1)
        if values:
            form.update(values)
        return render_template_string(
            PAGE, items=items, count=len(items),
            enabled_count=sum(bool(r["enabled"]) for r in items),
            profile_count=len(outbounds), profiles=outbounds,
            form=form, marker_names=routes.MARKERS, csrf=main.CSRF,
            notice=notice, editing=editing,
            submit_url="/admin/inputs" if editing is None else f"/admin/inputs/{editing}/edit"
        ), status

    @app.get("/admin/inputs")
    def input_routes_list():
        denied = authorized()
        return denied if denied is not None else show()

    @app.post("/admin/inputs")
    def input_routes_add():
        denied = authorized()
        if denied is not None:
            return denied
        csrf()
        vals = form_values()
        try:
            routes.add(main.DATA, vals)
        except (ValueError, LookupError, sqlite3.IntegrityError) as err:
            return show("شناسه تکراری یا اطلاعات نامعتبر: " + str(err), values=vals, status=400)
        return redirect("/admin/inputs", code=303)

    @app.route("/admin/inputs/<int:route_id>/edit", methods=["GET","POST"])
    def input_routes_edit(route_id):
        denied = authorized()
        if denied is not None:
            return denied
        try:
            old = routes.detail(main.DATA, route_id)
        except LookupError:
            abort(404)
        if request.method == "GET":
            return show(editing=route_id, values=old)
        csrf()
        vals = form_values()
        try:
            routes.update(main.DATA, route_id, vals)
        except (ValueError, LookupError, sqlite3.IntegrityError) as err:
            return show("ویرایش انجام نشد: " + str(err),
                        editing=route_id, values=vals, status=400)
        return redirect("/admin/inputs", code=303)

    @app.post("/admin/inputs/<int:route_id>/delete")
    def input_routes_delete(route_id):
        denied = authorized()
        if denied is not None:
            return denied
        csrf()
        routes.delete(main.DATA, route_id)
        return redirect("/admin/inputs", code=303)
