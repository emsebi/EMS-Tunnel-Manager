"""Admin-only Paqet profile UI (no background raw sockets or iptables changes)."""
import sqlite3
import subprocess
import re
from flask import abort, redirect, render_template_string, request, Response

import paqet_clients as store
from proxy_web import CSS

PAGE="""<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>EMS · Paqet</title>
""" + CSS + """
<div class="shell">
<header><div><div class="logo">EMSebi · Tunnel Manager</div>
<div class="sub">خروجی Paqet برای روترهای پشت NAT</div></div>
<div class="sub">نسخه ثبت تنظیمات · اجرای واقعی هسته نیازمند تست</div></header>
<nav class="nav"><a href="/admin/profiles">خروجی‌ها</a><a href="/admin/wg-inbounds">ورودی‌های WireGuard</a>
<a href="/admin/inputs">نشانه‌های ورودی</a><a class="active" href="/admin/paqet">Paqet</a></nav>
<h1>پروفایل‌های Paqet</h1>
<p class="muted">از داخل کانتینر به سرور خارج متصل می‌شود و یک SOCKS5 محلی ارائه می‌دهد؛
همین خروجی در لیست انتخابی WireGuard ورودی دیده می‌شود.</p>
<div class="grid">
<div class="kpi"><span>پروفایل Paqet</span><b>{{count}}</b></div>
<div class="kpi"><span>خروجی SOCKS5 تعریف‌شده</span><b>{{count}}</b></div>
<div class="kpi"><span>اتصال عملی تأییدشده</span><b>—</b></div>
<div class="kpi"><span>وضعیت NAT</span><b style="font-size:15px">نیازمند تست</b></div>
</div>
{% if notice %}<section class="panel" style="margin-top:13px"><p role="alert">{{notice}}</p></section>{% endif %}
<div class="layout">
<section class="panel"><h2>تونل‌ها و خروجی‌های Paqet</h2>
<div class="scroll"><table><thead><tr>
<th>نام</th><th>سرور مقصد</th><th>خروجی داخلی</th><th>وضعیت</th><th>عملیات</th>
</tr></thead><tbody>
{% for p in items %}<tr>
<td><strong>{{p.name}}</strong><div class="sub">KCP {{p.kcp_mode}} · {{p.connections}} connection(s)</div></td>
<td dir="ltr">{{p.remote_host}}:{{p.remote_port}}</td>
<td dir="ltr">SOCKS5 127.0.0.1:{{p.local_socks_port}}</td>
<td><span class="pill">تعریف‌شده، اجرا نشده</span></td>
<td><div class="actions">
<a class="button secondary" href="/admin/paqet/{{p.id}}/edit">ویرایش</a>
<a class="button secondary" href="/admin/paqet/{{p.id}}/config.yaml">Client YAML</a>
<form method="post" action="/admin/paqet/{{p.id}}/delete" onsubmit="return confirm('حذف Paqet و خروجی SOCKS متصل به آن؟')">
<input type="hidden" name="csrf" value="{{csrf}}"><button type="submit" class="danger">حذف</button></form>
</div></td></tr>{% endfor %}
</tbody></table></div>
{% if not items %}<p class="muted">پروفایل Paqet ثبت نشده است.</p>{% endif %}
</section>
<section class="panel" id="create"><h2>{{'ویرایش Paqet' if editing else 'ساخت خروجی Paqet'}}</h2>
<p class="note">کافی است مشخصات سرور خارج و کلید KCP مشترک را ثبت کنی. آدرس کارت شبکه و MAC در محیط واقعی به ارتباط Raw Packet وابسته‌اند. تشخیص محلی از داخل کانتینر ممکن است، ولی باید در تست عملی تأیید شود.</p>
<form method="post" action="{{submit_url}}">
<input type="hidden" name="csrf" value="{{csrf}}">
<label>نام خروجی<input name="name" maxlength="64" required
placeholder="Paqet-Germany" value="{{form.name}}"></label>
<div class="fields">
<label>IP یا دامنه سرور خارج<input name="remote_host" dir="ltr" required
placeholder="server.example.com" value="{{form.remote_host}}"></label>
<label>پورت Raw TCP سرور<input name="remote_port" type="number" min="1" max="65535"
required value="{{form.remote_port}}"></label>
<label>پورت SOCKS5 داخل کانتینر<input name="local_socks_port" type="number"
min="1024" max="65535" required value="{{form.local_socks_port}}"></label>
<label>حالت KCP<select name="kcp_mode">
{% for m in modes %}<option value="{{m}}" {% if form.kcp_mode==m %}selected{% endif %}>{{m}}</option>{% endfor %}
</select></label>
<label>تعداد کانکشن<input name="connections" type="number" min="1" max="256"
value="{{form.connections}}" required></label>
<label>کلید KCP مشترک<input name="kcp_key" type="password" autocomplete="new-password" value="{{form.kcp_key}}"
placeholder="{{'خالی = حفظ کلید قبلی' if editing else 'خالی = تولید خودکار کلید'}}">
</label>
<label>Network Interface محلی<input name="interface_name" dir="ltr"
placeholder="eth0" value="{{form.interface_name}}"></label>
<label>IPv4 محلی کانتینر<input name="local_ip" dir="ltr"
placeholder="192.168.10.2" value="{{form.local_ip}}"></label>
<label>MAC درگاه شبکه محلی<input name="gateway_mac" dir="ltr"
placeholder="aa:bb:cc:dd:ee:ff" value="{{form.gateway_mac}}"></label>
</div>
<label>کانفیگ سرور خارج یا توضیحات فنی (اختیاری)
<textarea name="server_reference" placeholder="کانفیگ دریافتی از سرور خارج؛ فقط ذخیره می‌شود">{{form.server_reference}}</textarea></label>
<div class="actions"><button type="submit">ذخیره پروفایل و ایجاد خروجی SOCKS</button>
<button type="submit" class="secondary" formaction="/admin/paqet/detect" formmethod="post">تشخیص خودکار کارت شبکه / IP / MAC</button>
<button type="submit" class="secondary" formaction="/admin/paqet/import" formmethod="post">خواندن اطلاعات کانفیگ سرور خارج</button>
{% if editing %}<a class="button secondary" href="/admin/paqet">انصراف</a>{% endif %}
</div></form>
</section>
</div>
<section class="panel"><h2>الزامات اتصال و تفاوت NAT</h2>
<div class="fields">
<div><strong>سمت خانه / پشت NAT</strong>
<p class="muted">Client اتصال را آغاز می‌کند؛ بنابراین معمولاً نیازی به Port Forward در روتر خانه نیست. با CGNAT، فیلترینگ یا NAT خاص، پاسخ‌دهی پایدار تضمین نمی‌شود.</p></div>
<div><strong>سرور خارج</strong>
<p class="muted">باید IP/دامنه قابل دسترس و پورت Raw TCP داشته باشد. مطابق توصیه هسته Paqet، برای سرویس از پورت غیراستاندارد مانند 9999 استفاده و قوانین جلوگیری از TCP RST را جداگانه بررسی کن.</p></div>
<div><strong>اجرای داخل MikroTik Container</strong>
<p class="muted">Raw sockets، دریافت/ارسال PCAP، دسترسی به MAC دروازه و وضعیت NAT شبکه VETH باید تست شوند. Docker معمولی با پورت Publish به‌تنهایی کافی نیست.</p></div>
<div><strong>انتخاب خروجی</strong>
<p class="muted">خروجی Paqet به لیست پروفایل‌ها افزوده می‌شود و می‌توان آن را برای WireGuard Inbound انتخاب کرد؛ هسته Xray/sing-box هنوز این مسیر را اجرا نمی‌کند.</p></div>
</div>
<div class="note">Paqet-Panel مرجع قابلیت‌هاست، نه کد قابل کپی: پنل آن Proprietary و هسته
<a href="https://github.com/hanselime/paqet">hanselime/paqet</a> با مجوز MIT است.
هنوز هیچ سرعت، پینگ، IP خروجی یا اتصال واقعی در EMS تأیید نشده است.</div>
</section>

<section class="panel"><h2>پیش‌نیاز اتصال انواع تانل (قبل از اجرا)</h2>
<p class="muted">این جدول برای انتخاب درست معماری است؛ پورت‌ها نمونه‌اند و باید طبق تنظیمات واقعی سرور تعیین شوند.</p>
<div class="scroll"><table>
<tr><th>روش / نقش</th><th>روتر خانه پشت NAT</th><th>نیاز سمت سرور خارج</th></tr>
<tr><td>Paqet (Client)</td><td>معمولاً بدون Port Forward در خانه، اما وابسته به نوع NAT و Raw Packet</td><td>آدرس قابل دسترس، پورت Raw TCP (ترجیحاً غیراستاندارد مانند 9999)، Firewall مناسب</td></tr>
<tr><td>VLESS / VMess / Reality</td><td>Client پشت NAT قابل استفاده</td><td>سرور قابل دسترس با پورت انتخابی (443 فقط نمونه)</td></tr>
<tr><td>Backhaul / Reverse TCP</td><td>در نقش اتصال‌گیرنده معمولاً بدون Forward</td><td>Listener قابل دسترس و پورت تعریف‌شده (2022 فقط نمونه)</td></tr>
<tr><td>WireGuard Client</td><td>اغلب پشت NAT قابل استفاده</td><td>سرور WireGuard با UDP قابل دسترس</td></tr>
<tr><td>GRE / IPIP</td><td>نیازمند مسیریابی عمومی یا NAT خاص؛ مناسب همه NATها نیست</td><td>پروتکل IP مستقل؛ صرفاً Forward کردن TCP 443/2022 کافی نیست</td></tr>
<tr><td>VXLAN / OpenVPN Server</td><td>اگر سرور پشت NAT باشد باید پورت UDP/TCP مربوط Forward شود</td><td>پورت و دسترسی وابسته به سناریو؛ VXLAN معمولاً UDP 4789</td></tr>
</table></div>
</section>
</div>
"""


def register(app, main):
    def authorized():
        if main.needs_password_change():
            return main.setup_page()
        if not main.admin_ok():
            return main.challenge()
        return None

    def csrf():
        if not main.hmac.compare_digest(request.form.get("csrf",""),main.CSRF):
            abort(403)

    def form_values():
        names = ("name","remote_host","remote_port","local_socks_port",
                 "interface_name","local_ip","gateway_mac","kcp_mode",
                 "connections","kcp_key","server_reference")
        return {key:request.form.get(key,"").strip() for key in names}

    def show(notice="",editing=None,form_values_=None,status=200):
        items=store.listing(main.DATA)
        form=dict(name="",remote_host="",remote_port="9999",
                  local_socks_port="1090",interface_name="",
                  local_ip="",gateway_mac="",kcp_key="",kcp_mode="fast",
                  connections=1,server_reference="")
        if form_values_:
            form.update(form_values_)
        return render_template_string(PAGE,items=items,count=len(items),
                form=form,csrf=main.CSRF,notice=notice,editing=editing,
                modes=store.MODE,
                submit_url="/admin/paqet" if not editing
                           else f"/admin/paqet/{editing}/edit"),status

    @app.get("/admin/paqet")
    def paqet_index():
        denial=authorized()
        return denial if denial is not None else show()

    @app.post("/admin/paqet")
    def paqet_add():
        denial=authorized()
        if denial is not None:return denial
        csrf()
        values=form_values()
        try:
            store.create(main.DATA,values)
            return redirect("/admin/paqet",303)
        except (ValueError,TypeError,LookupError,sqlite3.IntegrityError) as err:
            values["kcp_key"]=""
            return show("ثبت ناموفق: "+str(err),form_values_=values,status=400)



    @app.post("/admin/paqet/import")
    def paqet_import_server_config():
        denial=authorized()
        if denial is not None:return denial
        csrf()
        values=form_values()
        try:
            detected=store.import_server_reference(values["server_reference"])
        except ValueError as err:
            values["kcp_key"]=""
            return show("کانفیگ قابل تشخیص نیست: "+str(err),
                        form_values_=values,status=400)
        for key in ("remote_port","kcp_key","kcp_mode","connections"):
            if key in detected:
                values[key]=detected[key]
        if detected.get("remote_host") and not values["remote_host"]:
            values["remote_host"]=detected["remote_host"]
        msg=("پورت و تنظیمات KCP قابل شناسایی از YAML استخراج شد. "
             "آدرس عمومی سرور و تنظیمات شبکه کلاینت را بررسی کن؛ "
             "سپس ذخیره کن. این عمل هیچ تانلی را اجرا نمی‌کند.")
        return show(msg,form_values_=values)

    @app.post("/admin/paqet/detect")
    def paqet_autodetect():
        denial=authorized()
        if denial is not None:return denial
        csrf()
        values=form_values()
        found=store.detect_local_network()
        for key in ("interface_name","local_ip","gateway_mac"):
            if found.get(key):
                values[key]=found[key]
        notice=("مشخصات شبکه از داخل کانتینر خوانده شد؛ صحت کارت شبکه و دسترسی PCAP "
                "باید در تست واقعی بررسی شود. " +
                ("MAC یافت نشد؛ برای اجرای واقعی باید تکمیل شود." if not found["gateway_mac"] else
                 "MAC دروازه نیز یافت شد."))
        return show(notice,form_values_=values)

    @app.route("/admin/paqet/<int:id>/edit",methods=["GET","POST"])
    def paqet_edit(id):
        denial=authorized()
        if denial is not None:return denial
        try:
            old=store.detail(main.DATA,id)
        except LookupError:
            abort(404)
        if request.method=="GET":
            old["kcp_key"]=""
            return show(editing=id,form_values_=old)
        csrf()
        values=form_values()
        try:
            store.update(main.DATA,id,values)
            return redirect("/admin/paqet",303)
        except (ValueError,TypeError,LookupError,sqlite3.IntegrityError) as err:
            values["kcp_key"]=""
            return show("ویرایش ناموفق: "+str(err),editing=id,
                        form_values_=values,status=400)

    @app.post("/admin/paqet/<int:id>/delete")
    def paqet_delete(id):
        denial=authorized()
        if denial is not None:return denial
        csrf()
        store.delete(main.DATA,id)
        return redirect("/admin/paqet",303)

    @app.get("/admin/paqet/<int:id>/config.yaml")
    def paqet_export(id):
        denial=authorized()
        if denial is not None:return denial
        try:
            data=store.client_yaml(main.DATA,id)
        except LookupError:
            abort(404)
        except ValueError as err:
            return show("YAML هنوز قابل دریافت نیست: "+str(err),status=400)
        return Response(data,mimetype="text/yaml",
          headers={"Cache-Control":"no-store",
                   "Content-Disposition":f'attachment; filename="EMS-Paqet-client-{id}.yaml"'})
