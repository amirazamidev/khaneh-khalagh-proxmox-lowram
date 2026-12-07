# خانه خلاق · پرتال کم‌مصرف Proxmox

پرتال فارسی و راست‌چین مدیریت فضای کار اشتراکی، با FastAPI، SQLite و رابط وب بدون وابستگی به CDN. نسخهٔ سرور با یک پردازهٔ Uvicorn روی Debian/Ubuntu در مهمان Proxmox اجرا می‌شود.

## امکانات

- ثبت درخواست عضویت، تأیید و تعلیق حساب، مدیریت اعضا و پروفایل‌ها
- کانال‌های عمومی و پیام خصوصی، اطلاعیه‌ها، رویدادها و ثبت‌نام با ظرفیت مشخص
- رزرو اتاق و میز جلسه، فرصت‌های همکاری و تیکت پشتیبانی
- مدیریت مجوز اینترنت اعضا، اعتبارنامهٔ اختصاصی شبکه و رابط احراز هویت برای اتصال به MikroTik و FreeRADIUS

## نصب روی سرور

از کنسول **VM یا LXC** با systemd استفاده کنید. نصب‌گر برای اجرای داخل مهمان نوشته شده و روی میزبان Proxmox متوقف می‌شود. Debian 12/13 یا Ubuntu 22.04/24.04 نسخهٔ ۶۴بیتی، Python 3.10 به بالا، دسترسی root، اینترنت برای دریافت بسته‌ها، حداقل ۲۵۰ MiB رم در دسترس و ۱ GiB فضای آزاد لازم است. برای شروع یک پایلوت کوچک، حدود ۴۵۰ MiB رم در دسترس در نظر بگیرید.

اگر مهمان به مخزن خصوصی دسترسی Git دارد، داخل مهمان اجرا کنید:

```bash
git clone https://github.com/amirazamidev/khaneh-khalagh-proxmox-lowram.git
cd khaneh-khalagh-proxmox-lowram
sudo bash install.sh
```

می‌توانید با حساب مجاز از منوی **Code → Download ZIP** فایل پروژه را بگیرید و به مهمان منتقل کنید. پس از استخراج، در پوشه‌ای که `install.sh` قرار دارد همان فرمان نصب را اجرا کنید. در نشست root، `sudo` را حذف کنید. برای مشاهدهٔ منابع و پورت‌ها پیش از نصب از `bash install.sh --check` استفاده کنید.

نصب‌گر وابستگی‌ها، محیط مجازی Python، پوشه‌های داده و واحدهای systemd را آماده می‌کند و پس از راه‌اندازی، پاسخ `/api/health` را بررسی می‌کند. سرویس روی `127.0.0.1:8000` گوش می‌دهد. سقف حافظهٔ سرویس ۳۵۰ MiB و سهم CPU حداکثر ۱٫۵ هسته است. این اعداد تنظیمات systemd هستند و ظرفیت کاربر همزمان باید روی سرور مقصد اندازه‌گیری شود.

### راه‌اندازی حساب و HTTPS

```bash
sudo khaneh-create-admin
curl -fsS http://127.0.0.1:8000/api/health
```

فرمان ساخت مدیر، اطلاعات و رمز را تعاملی می‌گیرد. سپس [نمونهٔ Nginx](deploy/proxmox-lowram/nginx-https.example.conf) را با دامنه و گواهی معتبر خود تنظیم کنید و پیش از فعال‌سازی، `sudo nginx -t` را اجرا کنید. پورت عمومی را روی پراکسی HTTPS ارائه کنید و پورت ۸۰۰۰ را روی loopback نگه دارید. کوکی‌های نشست در نصب سرور به HTTPS نیاز دارند. برای اتصال MikroTik، دامنهٔ پرتال باید پیش از ورود در Walled Garden مجاز باشد. تنظیمات RouterOS و FreeRADIUS در [راهنمای MikroTik](mikrotik/README.md) آمده‌اند. درخواست‌های پل بررسی رمز RADIUS در نمونهٔ پراکسی عمومی مسدود شده‌اند.

### مسیرهای سرور

| مورد | مسیر یا نام |
|---|---|
| سرویس systemd | `khaneh-khalagh.service` |
| فایل‌های برنامه و محیط مجازی | `/opt/khaneh-khalagh/` |
| تنظیمات و کلیدها | `/etc/khaneh-khalagh/khaneh.env` |
| پایگاه دادهٔ پیش‌فرض | `/var/lib/khaneh-khalagh/khaneh.db` |
| پشتیبان‌های SQLite | `/var/backups/khaneh-khalagh/` |
| بررسی سلامت | `http://127.0.0.1:8000/api/health` |

`DB_PATH` مسیر فایل SQLite را تعیین می‌کند. `SECRET_KEY` کلید امضای نشست و `RADIUS_BRIDGE_SECRET` کلید مشترک پل احراز هویت است. نصب‌گر این کلیدها را در اولین نصب می‌سازد و `DEMO_MODE=0` و `COOKIE_SECURE=1` را تنظیم می‌کند. نسخهٔ واقعی بدون حساب‌های نمایشی شروع می‌شود.

### پشتیبان‌گیری و به‌روزرسانی

```bash
sudo khaneh-backup-db
sudo systemctl enable --now khaneh-backup.timer  # اختیاری
```

پشتیبان SQLite از پایگاه دادهٔ فعال گرفته می‌شود. پاک‌سازی فایل‌های قدیمی‌تر از ۱۴ روز در اجرای پشتیبان انجام می‌شود. برای بازیابی پس از خرابی مهمان، یک نسخهٔ رمزگذاری‌شده از پشتیبان و فایل تنظیمات را خارج از مهمان نگه دارید.

برای ارتقا ابتدا پشتیبان بگیرید، سپس از پوشهٔ پروژه `git pull --ff-only` یا نسخهٔ ZIP تازه را دریافت کنید و دوباره `sudo bash install.sh` را اجرا کنید. نصب مجدد فایل تنظیمات، حساب‌ها و پایگاه داده را حفظ می‌کند.

### عیب‌یابی

```bash
bash install.sh --check
sudo systemctl status khaneh-khalagh --no-pager
sudo journalctl -u khaneh-khalagh -n 100 --no-pager
curl -fsS http://127.0.0.1:8000/api/health
```

اگر پورت ۸۰۰۰ در اختیار سرویس دیگری است، پیش از نصب تداخل را داخل مهمان برطرف کنید. اگر بررسی سلامت موفق است و دامنه باز نمی‌شود، تنظیمات Nginx، DNS و گواهی HTTPS را بررسی کنید.

## توسعه و تست

با Python 3.10+ روی Linux یا macOS:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
DEMO_MODE=1 DB_PATH=demo.db python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

در Windows از `py -m venv .venv` و `.venv\Scripts\python.exe` استفاده کنید و `$env:DEMO_MODE = '1'` و `$env:DB_PATH = 'demo.db'` را در PowerShell تنظیم کنید. پرتال در `http://127.0.0.1:8000` در دسترس است. برای دیدن پیش‌نمایش مستقل با داده‌های نمونه، `preview.html` را باز کنید.

```bash
python -m pip install -r requirements.txt pytest httpx
python -m pytest -q
node tests/render-smoke.cjs
```

## ساختار مخزن

| مسیر | کاربرد |
|---|---|
| `app.py` | API، نشست‌ها و پایگاه داده |
| `static/` | صفحات و دارایی‌های رابط وب |
| `install.sh` و `deploy/proxmox-lowram/` | نصب Bash، سرویس‌ها، پشتیبان‌گیری و نمونهٔ Nginx |
| `mikrotik/` | الگوهای HotSpot و راهنمای اتصال |
| `tests/` | آزمون‌های API و رندر، و اسکریپت ساخت پیش‌نمایش |
| `README-original.md` و `legacy/` | مستند و دارایی‌های نسخهٔ اولیه |

چت با polling کار می‌کند. OTP پیامکی، اعلان موبایل، Accounting/CoA و قطع فوری نشست MikroTik پس از تعلیق عضو جزو قابلیت‌های آمادهٔ استقرار این بسته نیستند.
