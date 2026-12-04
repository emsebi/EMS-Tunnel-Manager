"""Approved four-column visual topology, saved routes, no fabricated telemetry.

Input -> Config/SOCKS -> Tunnel/Outbound -> Remote destination.
Admin can drag from an input to config, or tap input then config on mobile.
The exact same shared navbar is used by other admin pages.
"""
from flask import abort, redirect, render_template_string, request
import ingress_routes
import wg_inbounds
import proxy_profiles
import xray_runtime
import paqet_clients

NAV = """<nav class="ems-nav" aria-label="منوی اصلی مدیریت">
<a href="/admin/topology">داشبورد</a>
<a href="/admin/inputs">ورودی‌ها</a>
<a href="/admin/wg-inbounds">WireGuard</a>
<a href="/admin/profiles">کانفیگ‌ها</a>
<a href="/admin/paqet">Paqet</a>
<a href="/admin/xray">خروجی‌ها</a>
<a href="/admin/topology#destinations">مقصدها</a>
<a href="/admin/topology#routes">مسیریابی</a>
<a href="/admin/legacy">تنظیمات</a>
</nav>"""

CSS = """
<style>
:root{font-family:Tahoma,Arial,system-ui,sans-serif;color:#192940;background:#eef3f8}
*{box-sizing:border-box}body{margin:0;background:#eef3f8}
header{background:#111f35;color:#fff;padding:14px 24px;display:flex;align-items:center;
justify-content:space-between;gap:10px;flex-wrap:wrap}
header strong{font-size:19px}.subtitle{font-size:12px;color:#aabbd2}
.ems-nav{background:#14253e;padding:0 20px 12px;display:flex;gap:6px;flex-wrap:wrap}
.ems-nav a{font-size:13px;color:#e5edf8;text-decoration:none;border-radius:9px;
padding:8px 11px;white-space:nowrap}
.ems-nav a:hover,.ems-nav a.current{background:#315e9d;color:white}
.page{max-width:1460px;margin:auto;padding:20px}
h1{font-size:23px;margin:7px 0 5px}h2{font-size:17px;margin:6px 0 13px}
.muted{color:#5e7189;font-size:13px}.board{position:relative;min-width:970px;background:white;
border:1px solid #dce4ef;border-radius:16px;padding:16px 14px 38px;overflow:visible}
.board-scroll{overflow:auto;max-width:100%}
.columns{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:35px;position:relative;z-index:2;min-height:305px}
.stage{min-width:0;padding:11px;border-radius:12px;border:1px solid #dde4ed;
background:#f6f9fc;display:flex;flex-direction:column;gap:9px}
.stage h2{font-size:15px;margin:0 0 4px;text-align:center}
.stage.input{background:#ecf5ff}.stage.config{background:#e8f8f1}
.stage.outbound{background:#f3eeff}.stage.destination{background:#fff5e9}
.node{display:block;width:100%;position:relative;text-align:right;border:1px solid #d7e1eb;
background:white;color:#203553;border-radius:10px;padding:10px 11px;
cursor:pointer;font:inherit;min-height:56px;box-shadow:0 1px 3px #14243b0b}
.node:hover,.node:focus-visible{outline:2px solid #3581d2}
.node.selected{outline:2px solid #6d5ce7;background:#f7f5ff}
.node strong{display:block;font-size:13px}.node small{display:block;color:#62758c;font-size:11px;
margin-top:4px;overflow-wrap:anywhere}
.node .handle{position:absolute;left:-5px;top:45%;width:10px;height:10px;
border-radius:50%;background:#668dc5;border:2px solid #fff;box-shadow:0 0 0 1px #9db1c9}
.node.dest .handle{left:auto;right:-5px;background:#2a9d7c}
.stage .empty{font-size:12px;color:#718098;padding:14px 4px}
#connections{position:absolute;inset:0;z-index:3;pointer-events:none;overflow:visible}
#connections path{stroke-width:2.2;fill:none;opacity:.75}
.notice{margin:14px 0;background:#e2eaf8;padding:11px 14px;border-radius:9px;
font-size:13px;color:#335779}
.editor{display:grid;grid-template-columns:1fr 1.3fr;gap:16px;margin-top:16px}
.box{background:white;border:1px solid #dae4ef;border-radius:14px;padding:18px}
.box p{font-size:13px;line-height:1.8;color:#60718b}
label{display:block;margin:9px 0;font-size:13px;font-weight:600}
select,input{display:block;width:100%;padding:11px;border-radius:8px;background:#f7fafd;
border:1px solid #cfdae8;color:#172c46;margin:6px 0;font:inherit}
button.primary,a.primary{background:#286bcb;border:0;color:white;border-radius:8px;
padding:10px 17px;cursor:pointer;display:inline-block;text-decoration:none;font-size:13px}
#detail-link{margin-top:9px}.status{color:#b55d12;font-size:12px}
.controls{display:flex;gap:8px;flex-wrap:wrap}
@media(max-width:750px){.page{padding:12px}.editor{grid-template-columns:1fr}
header{padding:12px}.ems-nav{padding:6px} .board{min-width:980px}}
</style>
"""
PAGE = """<!doctype html><html lang="fa" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>EMS Tunnel Manager · نقشه مسیرها</title>""" + CSS + """
</head><body>
<header><strong>EMS Tunnel Manager</strong>
<span class="subtitle">نمای تصویری ورودی‌ها، کانفیگ‌ها، خروجی‌ها و مقصدها</span></header>
""" + NAV + """
<main class="page">
<h1>نقشه مسیریابی و مدیریت تانل‌ها</h1>
<p class="muted">با کشیدن خط یا انتخاب دو باکس، ورودی را به کانفیگ خروجی متصل کن. تنظیمات هر باکس در قسمت پایین باز می‌شود.</p>
{% if notice %}<div class="notice" role="alert">{{notice}}</div>{% endif %}
<div class="board-scroll"><div class="board" id="board">
<svg id="connections" aria-hidden="true"><defs>
<marker id="arrow" markerWidth="8" markerHeight="8" refX="5" refY="3"
orient="auto"><path d="M0 0 L6 3 L0 6z" fill="#6182ab"/></marker>
</defs></svg>
<div class="columns">
<section class="stage input"><h2>۱. ورودی کاربر / روتر</h2>
{% for i in inputs %}
<button type="button" class="node" draggable="true" data-node="input"
 data-id="{{i.kind}}:{{i.id}}" data-name="{{i.name}}" data-detail="{{i.detail}}"
 data-url="{{i.edit_url}}">
 <span class="handle"></span><strong>{{i.name}}</strong><small>{{i.detail}}</small></button>
{% endfor %}
{% if not inputs %}<div class="empty">ابتدا یک ورودی بساز</div>{% endif %}
<a href="/admin/inputs" class="muted">+ ورودی جدید</a></section>
<section class="stage config"><h2>۲. لینک کانفیگ / SOCKS</h2>
{% for p in profiles %}<button type="button" class="node" data-node="config"
 data-id="{{p.id}}" data-name="{{p.name}}" data-detail="{{p.protocol|upper}}: {{p.address}}:{{p.port}}"
 data-url="{{'/admin/paqet' if p.engine=='paqet' else '/admin/profiles/' ~ p.id ~ '/edit'}}">
 <span class="handle"></span><strong>{{p.name}}</strong>
 <small>{{'SOCKS5' if p.engine=='paqet' else 'Config / Link'}} · {{p.protocol|upper}}</small></button>{% endfor %}
{% if not profiles %}<div class="empty">کانفیگی ثبت نشده است</div>{% endif %}
<a href="/admin/profiles" class="muted">+ ثبت کانفیگ</a></section>
<section class="stage outbound" id="routes"><h2>۳. تانل / خروجی</h2>
{% for p in profiles %}<button type="button" class="node" data-node="outbound"
 data-id="{{p.id}}" data-name="{{p.name}}" data-detail="{{p.protocol|upper}} / {{p.engine}}"
 data-url="{{'/admin/paqet' if p.engine=='paqet' else '/admin/xray'}}">
 <span class="handle"></span><strong>{{p.protocol|upper}}</strong>
 <small>{{p.name}} · {{p.engine}}</small></button>{% endfor %}
{% if not profiles %}<div class="empty">خروجی ایجاد نشده است</div>{% endif %}</section>
<section class="stage destination" id="destinations"><h2>۴. سرورهای مقصد</h2>
{% for p in profiles %}<button type="button" class="node dest" data-node="destination"
 data-id="{{p.id}}" data-name="{{p.name}}" data-detail="{{p.address}}:{{p.port}}"
 data-url="{{'/admin/paqet' if p.engine=='paqet' else '/admin/profiles/' ~ p.id ~ '/edit'}}">
 <span class="handle"></span><strong>{{p.name}}</strong>
 <small dir="ltr">{{p.address}}:{{p.port}}</small></button>{% endfor %}
{% if not profiles %}<div class="empty">مقصدی ثبت نشده است</div>{% endif %}</section>
</div>
</div></div>
<div class="notice">خطوط موجود فقط نگاشت‌های ذخیره‌شده را نشان می‌دهند؛ **سرعت و Ping نمایش داده نمی‌شوند مگر واقعاً اندازه‌گیری شوند.** برای انتخاب مسیر در موبایل روی ورودی و سپس روی کانفیگ بزن.</div>
<section class="editor">
<div class="box">
<h2>تنظیمات اتصال انتخاب‌شده</h2>
<p id="selected-type">برای مشاهده جزئیات، یک باکس در نقشه را انتخاب کن.</p>
<strong id="selected-name">—</strong><p id="selected-detail">—</p>
<a id="detail-link" href="/admin/profiles" class="primary" style="display:none">ویرایش تنظیمات باکس</a>
<p class="status">هیچ وضعیت ساختگی «متصل» یا شمارنده ترافیک نمایش داده نمی‌شود.</p>
</div>
<div class="box">
<h2>اتصال ورودی به خروجی با خط</h2>
<p id="mapping-msg">یک ورودی را انتخاب و روی باکس کانفیگ مقصد بزن یا ورودی را روی آن بکش.</p>
<form action="/admin/topology/link" method="post" id="mapping-form">
<input type="hidden" name="csrf" value="{{csrf}}">
<input type="hidden" name="input_key" id="input_key">
<label>خروجی انتخاب‌شده
<select name="profile_id" id="profile_id" required>
<option value="">انتخاب کن</option>
{% for p in profiles %}<option value="{{p.id}}">{{p.name}} ({{p.protocol|upper}})</option>{% endfor %}
</select></label>
<button type="submit" class="primary" id="save-link" disabled>ذخیره اتصال</button>
</form>
<p class="muted">حذف یا جابه‌جایی خط فقط رکورد مسیریابی را تغییر می‌دهد، نه تنظیمات اصلی پروفایل یا کلیدهای WireGuard.</p>
</div>
</section>
</main>
<script>
const saved={{links|tojson}};
const board=document.getElementById('board'),svg=document.getElementById('connections');
const all=[...board.querySelectorAll('[data-node]')];
let selectedInput=null, selectedElement=null;
function lookup(kind,id){return all.find(x=>x.dataset.node===kind && x.dataset.id===String(id));}
function showDetail(el){
  all.forEach(x=>x.classList.remove('selected'));el.classList.add('selected');
  document.getElementById('selected-name').textContent=el.dataset.name;
  document.getElementById('selected-detail').textContent=el.dataset.detail;
  document.getElementById('selected-type').textContent=
     {input:'ورودی',config:'کانفیگ / SOCKS',outbound:'تانل / خروجی',destination:'سرور مقصد'}[el.dataset.node]||'';
  const link=document.getElementById('detail-link');
  link.href=el.dataset.url;link.style.display='';
}
function chooseInput(el){
 selectedInput=el.dataset.id;
 document.getElementById('input_key').value=selectedInput;
 document.getElementById('save-link').disabled=false;
 document.getElementById('mapping-msg').textContent='ورودی '+el.dataset.name+' انتخاب شد. روی کانفیگ مقصد بزن.';
}
function chooseOutput(el){
 if(!selectedInput){document.getElementById('mapping-msg').textContent='ابتدا یک ورودی انتخاب کن.';return;}
 document.getElementById('profile_id').value=el.dataset.id;
 document.getElementById('mapping-msg').textContent='مسیر انتخاب شد. برای ثبت خط روی ذخیره اتصال بزن.';
}
all.forEach(el=>{
 el.addEventListener('click',()=>{
   showDetail(el);
   if(el.dataset.node==='input')chooseInput(el);
   else if(el.dataset.node==='config')chooseOutput(el);
 });
 if(el.dataset.node==='input')el.addEventListener('dragstart',event=>{
   chooseInput(el);
   event.dataTransfer.setData('text/plain',el.dataset.id);
   event.dataTransfer.effectAllowed='link';
 });
 if(el.dataset.node==='config'){
   el.addEventListener('dragover',e=>e.preventDefault());
   el.addEventListener('drop',e=>{
     e.preventDefault();
     const source=e.dataTransfer.getData('text/plain');
     if(!/^(wg|route):[0-9]+$/.test(source))return;
     selectedInput=source;
     document.getElementById('input_key').value=source;
     document.getElementById('save-link').disabled=false;
     chooseOutput(el);showDetail(el);
     document.getElementById('mapping-form').requestSubmit();
   });
 }
});
function connector(a,b,color){
 if(!a||!b)return;
 const root=board.getBoundingClientRect(),ra=a.getBoundingClientRect(),rb=b.getBoundingClientRect();
 const x1=ra.left-root.left,y1=ra.top-root.top+ra.height/2;
 const x2=rb.right-root.left,y2=rb.top-root.top+rb.height/2;
 const path=document.createElementNS('http://www.w3.org/2000/svg','path');
 path.setAttribute('d','M '+x1+' '+y1+' C '+(x1-18)+' '+y1+', '+(x2+18)+' '+y2+', '+x2+' '+y2);
 path.setAttribute('stroke',color);path.setAttribute('marker-end','url(#arrow)');
 svg.appendChild(path);
}
function redraw(){
 svg.querySelectorAll(':scope > path').forEach(p=>p.remove());
 svg.setAttribute('width',board.clientWidth);svg.setAttribute('height',board.clientHeight);
 saved.forEach(row=>connector(lookup('input',row.key),
                         lookup('config',row.profile_id),'#527ec7'));
 const unique=[...new Set(saved.map(x=>x.profile_id))];
 unique.forEach(id=>{
   connector(lookup('config',id),lookup('outbound',id),'#8065c1');
   connector(lookup('outbound',id),lookup('destination',id),'#2b9c82');
 });
}
window.addEventListener('resize',redraw);
window.addEventListener('load',redraw);
if(window.ResizeObserver)new ResizeObserver(redraw).observe(board);
</script></body></html>
"""


def register(app, main):
    def authorized():
        if main.needs_password_change(): return main.setup_page()
        if not main.admin_ok(): return main.challenge()
        return None

    @app.get("/admin/topology")
    def topology_page():
        denial=authorized()
        if denial is not None:return denial
        profiles=proxy_profiles.listing(main.DATA)
        routes=ingress_routes.listing(main.DATA)
        wg=wg_inbounds.listing(main.DATA)
        inputs=[]
        links=[]
        for row in routes:
            inputs.append(dict(kind="route",id=row["id"],name=row["name"],
                  detail=f"{row['marker_type']}: {row['marker_value']}",
                  edit_url=f"/admin/inputs/{row['id']}/edit"))
            if row["profile_id"] and row["enabled"]:
                links.append(dict(key=f"route:{row['id']}",profile_id=row["profile_id"]))
        for row in wg:
            inputs.append(dict(kind="wg",id=row["id"],name=row["name"],
                    detail=f"WireGuard UDP {row['listen_port']} · {row['client_address']}",
                    edit_url=f"/admin/wg-inbounds/{row['id']}/edit"))
            if row["outbound_profile_id"] and row["enabled"]:
                links.append(dict(key=f"wg:{row['id']}",profile_id=row["outbound_profile_id"]))
        return render_template_string(PAGE,inputs=inputs,profiles=profiles,
                       links=links,csrf=main.CSRF,notice=request.args.get("msg","")[:90])

    @app.post("/admin/topology/link")
    def topology_link():
        denial=authorized()
        if denial is not None:return denial
        if not main.hmac.compare_digest(request.form.get("csrf",""),main.CSRF):
            abort(403)
        key=request.form.get("input_key","")
        p=request.form.get("profile_id","")
        if not p.isdecimal() or not key:
            abort(400)
        try:
            kind,value=key.split(":",1)
            if not value.isdecimal() or len(value)>12:
                abort(400)
            if kind=="route":
                ingress_routes.bind_output(main.DATA,int(value),int(p))
            elif kind=="wg":
                wg_inbounds.bind_output(main.DATA,int(value),int(p))
            else:
                abort(400)
        except (LookupError,ValueError):
            abort(404)
        return redirect("/admin/topology?msg=مسیر+ثبت+شد",code=303)
