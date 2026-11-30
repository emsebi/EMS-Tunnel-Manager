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
sh install.sh
```

پورت پیش‌فرض 8096 است. هنگام نصب تازه، صفحه /admin رمز دلخواه مدیر را همراه کد راه‌اندازی یک‌بارمصرف دریافت می‌کند. دستور دریافت کد: `docker exec ems-tunnel-manager cat /data/setup-code` و دستور ریست رمز: `docker exec -it ems-tunnel-manager python3 /app/webapp.py reset-password`. ورود با نام کاربری `admin` است. پنل را فقط روی شبکه مدیریت مجاز یا پشت HTTPS معتبر قرار دهید.

صفحه اصلی برای کاربر و /admin برای مدیر است. برای نصب PWA و حفاظت از رمز مدیر از HTTPS معتبر و شبکه مجاز استفاده کنید.

## اتصال دو سرور

روی هر دو سرور نصب کنید؛ کلید عمومی هر طرف را در طرف مقابل وارد کنید، آدرس‌های تانل را در یک subnet مجزا و endpoint و پورت UDP را مشخص کنید. فقط کلید عمومی را به اشتراک بگذارید. پورت UDP پیش‌فرض 51820 است. هر پروفایل WireGuard فعلاً Peer /32 دارد؛ **مسیر‌دهی اینترنت کاربران به هر تانل، SNAT/DSCP چندمسیره، VLESS، VMess، BackPack، Backhaul و سازگاری RouterOS Container هنوز پیاده‌سازی و تست نشده‌اند.**

[راهنمای کامل نصب و خروجی Docker](docs/WEB_PANEL.md) · [راهنمای CLI](docs/TUNNEL_GATEWAY.md)

**وضعیت:** نسخه آزمایشی روی Docker نصب و HTTP بررسی شده است؛ تست واقعی دو سمت تانل، Failover، انتخاب خودکار چند پروتکل و سازگاری RouterOS Container هنوز تأیید نشده‌اند.

## حمایت مالی و ارتباط

- [حمایت ریالی](https://reymit.ir/EMSebi)
- [تلگرام @EMSebi](https://t.me/EMSebi)


## First login / نخستین ورود

New installs: open `http://VM_LAN_IP:8096/admin`; enter the one-time code printed by `docker exec ems-tunnel-manager cat /data/setup-code`, then choose an admin password. Existing installations: use `docker exec -it ems-tunnel-manager python3 /app/webapp.py reset-password` if the password is unknown. On Linux Docker hosts, `sh update.sh` upgrades without removing the persistent volume. **Web update button checks only; it does not install updates.** See [Access and recovery](docs/ACCESS_RECOVERY.md).


## پنل چندتانلی

پس از آپدیت روی Linux Docker: `http://VM_IP:8096/admin` → صفحه مدیریت چندتانلی. برای هر تانل نام، IP/DNS سمت مقصد، پورت و IPهای دو طرف را وارد کنید. فایل `Destination config` و `Server setup script` حاوی کلید خصوصی سرور مقصد است؛ فقط از طریق اتصال امن به مدیر سرور برسانید. قبل از آزمون شبکه، UDP سمت مقصد را باز کنید. دکمه Bandwidth نیازمند `iperf3 -s -B REMOTE_TUNNEL_IP` در سرور مقصد است.

**این قابلیت صرفاً مدیریت اتصال نقطه‌به‌نقطه چند WireGuard است.** تا زمان پیاده‌سازی مطمئن Gateway مسیریابی چندخروجی، نباید انتظار داشته باشید خروجی کاربران MikroTik از آن عبور کند.
