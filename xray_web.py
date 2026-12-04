"""Admin Xray-runtime control using the existing EMS visual language/nav."""
from flask import abort, redirect, render_template_string, request
import proxy_profiles
import xray_runtime as core
from proxy_web import CSS

PAGE = """<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>هسته Xray · EMS Tunnel Manager</title>
""" + CSS + """
<div class="shell">
<header><div><div class="logo">EMSebi · Tunnel Manager</div>
<div class="sub">Xray Core · اجرای واقعی کانفیگ‌های ذخیره‌شده</div></div>
<div class="sub">نمای فعلی حفظ شده · کنترل هسته جدا از پیش‌نویس‌ها</div></header>
<nav class="nav"><a href="/admin/profiles">پروفایل‌ها</a>
<a href="/admin/inputs">ورودی‌ها و مسیرها</a>
<a href="/admin/wg-inbounds">ورودی WireGuard</a>
<a href="/admin/paqet">Paqet</a>
<a class="active" href="/admin/xray">اجرای Xray</a>
</nav>
<h1>تست عملی خروجی‌های Xray</h1>
<p class="muted">پروفایل‌های VLESS / VMess / Reality با لینک کامل، یا خروجی Paqet-SOCKS محلی را انتخاب کن. پس از فعال‌کردن، برای هر پروفایل یک SOCKS5 فقط روی Loopback کانتینر ساخته می‌شود.</p>
<div class="grid">
<div class="kpi"><span>هسته Xray نصب‌شده</span><b style="font-size:18px">{{'بله' if state.core_available else 'خیر'}}</b></div>
<div class="kpi"><span>پردازش در حال اجرا</span><b style="font-size:18px">{{'بله' if state.running else 'خیر'}}</b></div>
<div class="kpi"><span>پروفایل قابل انتخاب</span><b>{{profiles|length}}</b></div>
<div class="kpi"><span>ارتباط خروجی واقعی</span><b style="font-size:18px">تست جداگانه</b></div>
</div>
{% if notice %}<section class="panel" style="margin-top:15px"><p role="alert">{{notice}}</p></section>{% endif %}
<div class="layout">
<section class="panel"><h2>فعال‌سازی خروجی‌ها</h2>
<div class="note">پروفایل‌های انتخاب‌شده به Inbound SOCKS جدا و Outbound مخصوص خودشان متصل می‌شوند؛ هنگام قطع خروجی **اتصال مستقیم WAN جایگزین نمی‌شود**. برای تغییر مجموعه، ابتدا Stop کن.</div>
<form method="post" action="/admin/xray/start">
<input type="hidden" name="csrf" value="{{csrf}}">
<div class="scroll"><table><thead><tr><th>انتخاب</th><th>پروفایل</th><th>سرور</th><th>SOCKS داخل کانتینر</th></tr></thead><tbody>
{% for p in profiles %}<tr>
<td><input type="checkbox" name="profiles" value="{{p.id}}" style="width:auto" {% if p.id in selected %}checked{% endif %}></td>
<td><strong>{{p.name}}</strong><div class="sub">{{p.protocol|upper}} / {{p.security}}</div></td>
<td dir="ltr">{{p.address}}:{{p.port}}</td>
<td dir="ltr">127.0.0.1:{{12000 + p.id}}</td></tr>{% endfor %}
</tbody></table></div>
<div class="actions"><button type="submit" {% if state.running or not state.core_available %}disabled{% endif %}>ساخت کانفیگ و اجرای Xray</button></div>
</form>
<form method="post" action="/admin/xray/stop">
<input type="hidden" name="csrf" value="{{csrf}}">
<button class="danger" type="submit" {% if not state.running %}disabled{% endif %}>توقف Xray</button>
</form>
</section>
<section class="panel"><h2>تست واقعی خروجی و IP</h2>
<p class="muted">بعد از اجرای Xray، برای هر Outbound از یک SOCKS داخلی درخواست HTTPS ارسال می‌شود. IP نمایش داده‌شده نتیجه پاسخ واقعی سرور بررسی IP است.</p>
{% for p in profiles %}
<form method="post" action="/admin/xray/probe/{{p.id}}" style="margin-bottom:8px">
<input type="hidden" name="csrf" value="{{csrf}}">
<button type="submit" class="secondary" {% if not state.running %}disabled{% endif %}>تست IP خروجی — {{p.name}}</button></form>
{% endfor %}
<div class="note">این نسخه هنوز IP خام روتر را از طریق VETH به SOCKS تبدیل نمی‌کند. عبور کامل ترافیک LAN، مسیرهای DSCP/NAT، WireGuard Inbound و موتور Paqet Raw TCP جداگانه نیازمند پیاده‌سازی و آزمون‌اند.</div>
</section></div>
</div>"""


def register(app, main):
    def auth():
        if main.needs_password_change():
            return main.setup_page()
        if not main.admin_ok():
            return main.challenge()
        return None

    def csrf():
        if not main.hmac.compare_digest(request.form.get("csrf",""), main.CSRF):
            abort(403)

    def shown(notice=""):
        profiles=[p for p in proxy_profiles.listing(main.DATA)
                  if (p["engine"]=="xray" and p["protocol"] in ("vless","vmess"))
                  or (p["engine"]=="paqet" and p["protocol"]=="socks")]
        state=core.status(main.DATA)
        return render_template_string(PAGE,profiles=profiles,state=state,
                                      csrf=main.CSRF,selected=set(),notice=notice)

    @app.get("/admin/xray")
    def xray_index():
        denial=auth()
        return denial if denial is not None else shown()

    @app.post("/admin/xray/start")
    def xray_start():
        denial=auth()
        if denial is not None: return denial
        csrf()
        try:
            ids=request.form.getlist("profiles")
            response=core.start(main.DATA,ids)
            return redirect("/admin/xray",code=303)
        except (ValueError,RuntimeError,LookupError,OSError) as err:
            # Error must not expose profile secrets or core logs
            return shown("اجرای هسته ناموفق: " + str(err)[:160]),400

    @app.post("/admin/xray/stop")
    def xray_stop():
        denial=auth()
        if denial is not None:return denial
        csrf()
        core.stop(main.DATA)
        return redirect("/admin/xray",code=303)

    @app.post("/admin/xray/probe/<int:profile_id>")
    def xray_probe(profile_id):
        denial=auth()
        if denial is not None:return denial
        csrf()
        try:
            result=core.probe(main.DATA,profile_id)
            if result["success"]:
                return shown("آزمایش واقعی موفق: IP خروجی "+result["exit_ip"])
            return shown("تست ناموفق: "+result["error"]),502
        except (ValueError,RuntimeError) as err:
            return shown("تست امکان‌پذیر نیست: "+str(err)[:160]),400
