# EMSebi · مدیریت تانل

[English](README.md) | **فارسی**

## تصاویر واقعی پنل

تصاویر از اجرای واقعی برنامه در کانتینر آزمایشی بدون اطلاعات کاربران یا روتر واقعی گرفته شده‌اند.

**صفحه کاربر**

![صفحه کاربر](docs/screenshots/user.png)

**پنل مدیریت**

![پنل مدیریت](docs/screenshots/admin.png)


پنل مستقل مدیریت تانل WireGuard روی Linux و Docker، با رابط ساده کاربر و بخش تخصصی مدیریت. این برنامه تنظیمات Routing، NAT، Mangle یا فایروال MikroTik را خودکار تغییر نمی‌دهد.

## امکانات نسخه آزمایشی 0.2.0

- مشاهده وضعیت آخرین Handshake در صفحه کاربر، با انتخاب زبان فارسی یا انگلیسی.
- پنل مدیریت برای ساخت کلید محلی و تنظیم یک Peer و فعال یا متوقف کردن تانل.
- QR Code برای اشتراک آدرس پنل و قابلیت PWA با HTTPS معتبر.
- ذخیره تنظیمات در Volume مستقل Docker.
- ابزار خط فرمان برای بررسی ارتباط و تست سرعت iperf3 با سرور مجاز مقابل.

## نصب

```bash
git clone https://github.com/emsebi/EMS-Tunnel-Manager.git
cd EMS-Tunnel-Manager
sh install.sh
```

پورت پیش‌فرض 8096 است و ابتدا فقط روی Loopback میزبان باز می‌شود. در فایل .env مقدار EMS_BIND_IP را روی IP شبکه میزبان و EMS_PUBLIC_URL را روی آدرس واقعی پنل قرار دهید. سپس docker compose up -d را اجرا کنید. در نصب تازه نام کاربری admin و رمز موقت EMSebi-Setup-2026 است؛ تغییر رمز از وب در اولین ورود اجباری است.

صفحه اصلی برای کاربر و /admin برای مدیر است. برای نصب PWA و حفاظت از رمز مدیر از HTTPS معتبر و شبکه مجاز استفاده کنید.

## اتصال دو سرور

روی هر دو سرور نصب کنید؛ کلید عمومی هر طرف را در طرف مقابل وارد کنید، آدرس‌های تانل را در یک subnet مجزا و endpoint و پورت UDP را مشخص کنید. فقط کلید عمومی را به اشتراک بگذارید. پورت UDP پیش‌فرض 51820 است. این پنل فقط Peer /32 را مدیریت می‌کند؛ مسیرهای LAN و فایروال بر عهده مدیر شبکه‌اند.

[راهنمای کامل نصب و خروجی Docker](docs/WEB_PANEL.md) · [راهنمای CLI](docs/TUNNEL_GATEWAY.md)

**وضعیت:** نسخه آزمایشی روی Docker نصب و HTTP بررسی شده است؛ تست واقعی دو سمت تانل، Failover، انتخاب خودکار چند پروتکل و سازگاری RouterOS Container هنوز تأیید نشده‌اند.

## حمایت مالی و ارتباط

- [حمایت ریالی](https://reymit.ir/EMSebi)
- [تلگرام @EMSebi](https://t.me/EMSebi)


## First login / نخستین ورود

New installs: open `http://VM_LAN_IP:8096/admin`; enter the one-time code printed by `docker exec ems-tunnel-manager cat /data/setup-code`, then choose an admin password. Existing installations: use `docker exec -it ems-tunnel-manager python3 /app/webapp.py reset-password` if the password is unknown. On Linux Docker hosts, `sh update.sh` upgrades without removing the persistent volume. **Web update button checks only; it does not install updates.** See [Access and recovery](docs/ACCESS_RECOVERY.md).
