> **اصلاح معماری اصلی (۲۰۲۶/۱۲/۰۱):** پروژه جایگزین سبک x-ui است. **WireGuard فقط ورودی از MikroTik به کانتینر** است؛ هر ورودی WireGuard از بخش Routing به یکی از خروجی‌های VLESS، VMess، Reality و سایر پروکسی‌ها متصل می‌شود. در نسخه UI جدید، صفحه `/admin/wg-inbounds` برای ایجاد ورودی و دانلود اسکریپت MikroTik وجود دارد. کد قدیمی WireGuard به‌عنوان خروجی صرفاً آزمایشگاه Legacy است و هدف اصلی نیست. [سناریوی مرجع تأییدشده توسط کاربر](docs/TESTED_XUI_BASELINE.md).

# EMSebi · مدیریت تانل

[English](README.md) | **فارسی**

## تصاویر واقعی پنل

تصاویر از اجرای واقعی برنامه در کانتینر آزمایشی بدون اطلاعات کاربران یا روتر واقعی گرفته شده‌اند.

**صفحه کاربر**

![صفحه کاربر](docs/screenshots/user.png)

**پنل مدیریت**

![پنل مدیریت](docs/screenshots/admin.png)


پنل مستقل مدیریت تانل WireGuard روی Linux و Docker، با رابط ساده کاربر و بخش تخصصی مدیریت. این برنامه تنظیمات Routing، NAT، Mangle یا فایروال MikroTik را خودکار تغییر نمی‌دهد.

## امکانات نسخه آزمایشی چندتانلی (در حال توسعه)

- مشاهده وضعیت آخرین Handshake در صفحه کاربر، با انتخاب زبان فارسی یا انگلیسی.
- صفحه اصلی مدیریت برای تعریف چند تانل مستقل WireGuard، ساخت دو سمت کانفیگ، Start/Stop، Handshake و میزان ترافیک RX/TX.
- دانلود فایل کانفیگ و اسکریپت راه‌اندازی Ubuntu/Debian برای سرور مقصد.
- اجرای Ping و iperf3 از همان اینترفیس تانل (تست سرعت نیازمند iperf3 Server سمت مقصد است).
- فرم تک‌تانلی قدیمی در مسیر /admin/legacy باقی مانده است.
- QR Code برای اشتراک آدرس پنل و قابلیت PWA با HTTPS معتبر.
- ذخیره تنظیمات در Volume مستقل Docker.
- ابزار خط فرمان برای بررسی ارتباط و تست سرعت iperf3 با سرور مجاز مقابل.

## نصب

```bash
git clone https://github.com/emsebi/EMS-Tunnel-Manager.git
cd EMS-Tunnel-Manager
bash install.sh
```

پورت پیش‌فرض 8096 است. اسکریپت نصب پورت آزاد، URL عمومی، نام کاربری و رمز مدیر را می‌پرسد. برای تغییر پورت از `bash install.sh port` و برای تغییر اطلاعات مدیر از صفحه تنظیمات مدیر یا `docker exec -it ems-tunnel-manager python3 /app/webapp.py reset-password` استفاده کنید. در نصب دستی Docker، راه‌اندازی مرورگر با کد یک‌بارمصرف همچنان در دسترس است. شبکه مدیریت مجاز یا HTTPS معتبر توصیه می‌شود.

صفحه اصلی برای کاربر و /admin برای مدیر است. برای نصب PWA و حفاظت از رمز مدیر از HTTPS معتبر و شبکه مجاز استفاده کنید.

## اتصال دو سرور

روی هر دو سرور نصب کنید؛ کلید عمومی هر طرف را در طرف مقابل وارد کنید، آدرس‌های تانل را در یک subnet مجزا و endpoint و پورت UDP را مشخص کنید. فقط کلید عمومی را به اشتراک بگذارید. پورت UDP پیش‌فرض 51820 است. هر پروفایل WireGuard فعلاً Peer /32 دارد؛ **مسیر‌دهی اینترنت کاربران به هر تانل، SNAT/DSCP چندمسیره، VLESS، VMess، BackPack، Backhaul و سازگاری RouterOS Container هنوز پیاده‌سازی و تست نشده‌اند.**

[راهنمای کامل نصب و خروجی Docker](docs/WEB_PANEL.md) · [راهنمای CLI](docs/TUNNEL_GATEWAY.md)

**وضعیت:** نسخه آزمایشی روی Docker نصب و HTTP بررسی شده است؛ تست واقعی دو سمت تانل، Failover، انتخاب خودکار چند پروتکل و سازگاری RouterOS Container هنوز تأیید نشده‌اند.

## حمایت مالی و ارتباط

- [حمایت ریالی](https://reymit.ir/EMSebi)
- [تلگرام @EMSebi](https://t.me/EMSebi)


## First login / نخستین ورود

For a manual Docker installation, open `/admin` and use the one-time setup code. With the interactive installer, log in using the administrator credentials entered during setup. Update from the original directory using `bash install.sh update`; the web update button checks only.


## پنل چندتانلی

پس از آپدیت روی Linux Docker: `http://VM_IP:8096/admin` → صفحه مدیریت چندتانلی. برای هر تانل نام، IP/DNS سمت مقصد، پورت و IPهای دو طرف را وارد کنید. فایل `Destination config` و `Server setup script` حاوی کلید خصوصی سرور مقصد است؛ فقط از طریق اتصال امن به مدیر سرور برسانید. قبل از آزمون شبکه، UDP سمت مقصد را باز کنید. دکمه Bandwidth نیازمند `iperf3 -s -B REMOTE_TUNNEL_IP` در سرور مقصد است.

**این قابلیت صرفاً مدیریت اتصال نقطه‌به‌نقطه چند WireGuard است.** تا زمان پیاده‌سازی مطمئن Gateway مسیریابی چندخروجی، نباید انتظار داشته باشید خروجی کاربران MikroTik از آن عبور کند.


## رابط جدید مدیریت پروفایل‌ها

در نسخه آزمایشی UI مسیر اصلی `/admin` به صفحه **پروفایل‌ها** می‌رود. امکانات قابل بررسی:
- ثبت لینک‌های VLESS، VMess، Trojan، Shadowsocks و کانفیگ JSON خام و ورود دستی سرور.
- ثبت نام، موتور (Xray / sing-box / Backhaul / BackPack / Custom)، Transport، Reality/TLS، SNI، پورت و توضیحات.
- ویرایش و حذف پروفایل؛ ذخیره دائمی اطلاعات در Volume مربوط به `/data`.
- نمایش ورودی MikroTik و نام خروجی/Route فقط برای طراحی و ثبت اطلاعات (بدون اعمال پالیسی).
- جای مشخص برای Ping، تست لینک، سرعت و IP خروجی؛ دکمه‌ها تا اتصال هسته واقعی غیرفعال‌اند.

**این نسخه مدیریت اطلاعات و UI است**: وارد کردن یک لینک به معنای آنلاین‌شدن تانل نیست و مقدار سرعت/پینگ ساختگی تولید نمی‌شود. اطلاعات حساس لینک‌ها را فقط از پنل Admin قابل دسترس نگه دارید.


## مدیریت ورودی‌ها و خروجی‌ها (UI)

در پنل Admin از منوی **«ورودی‌ها و مسیرها»** مسیر \`/admin/inputs\` را باز کنید. ورودی را با یک نام دلخواه و نوع شناسه تعریف کنید: Source NAT IP، DSCP، Address List، Source CIDR، Routing Mark، VETH/Interface، VLAN، TCP/UDP Port یا Custom Tag. سپس **پروفایل خروجی** را از فهرست VLESS/VMess/Reality و پروفایل‌های قبلی انتخاب و ذخیره کنید.

برای نمونه، دو ورودی مستقل می‌توانند با مقدارهای SNAT مختلف به یک خروجی Germany متصل باشند. یک شناسه تکراری با نوع مشابه رد می‌شود، نگاشت‌های خروجی هنگام تغییر نام پروفایل حفظ می‌مانند، و با حذف یک پروفایل، ورودی‌ها باقی می‌مانند ولی بدون خروجی می‌شوند.

**این گزینه‌ها تا تأیید UI صرفاً رکوردهای طراحی هستند، نه پالیسی فعال شبکه.** نام Address List یا Routing Mark داخل روتر به‌طور خودکار با Packet به Docker منتقل نمی‌شود؛ سناریوی حمل نشانه در تست فنی آینده انتخاب خواهد شد.

مراحل بعدی شامل TCP Mux، Split Tunnel، سرویس‌های دائم و reconnect، و پشتیبانی عملی هسته‌های Xray/sing-box/Backhaul است. مستند مرجع: [Roadmap Persistent Tunnels](docs/ROADMAP_PERSISTENT_TUNNELS.md).


## ورودی واقعی از MikroTik، خروجی پروکسی

پس از ساخت دو پروفایل خروجی در `/admin/profiles`، در بخش `/admin/wg-inbounds` دو ورودی WireGuard ایجاد و هرکدام را به یک خروجی انتخاب‌شده متصل کنید. برای هر ورودی فایل `.rsc` مخصوص RouterOS 7 قابل دانلود است. این فایل **شامل کلید خصوصی** است و باید محرمانه بماند. **تا زمان اتصال هسته در مرحله بعد، ذخیره کانفیگ به‌معنی اجرای WireGuard، فعال‌شدن Routing یا برقرارشدن ارتباط نیست.**
