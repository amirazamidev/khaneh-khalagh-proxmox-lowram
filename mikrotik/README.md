# راهنمای اتصال خانه خلاق به MikroTik / FreeRADIUS

## مدل مورد نظر

عضویت، مشخصات، رمز عبور وب‌اپ، تأیید مدیریت و پیام‌های اعضا **فقط در سرور خانه خلاق** ثبت می‌شوند. MikroTik نقش NAS/HotSpot را برعهده دارد. فایل‌های `login.html` و `status.html` صفحات عمومی روتر هستند؛ آن‌ها «حساب کاربر» ایجاد نمی‌کنند.

## مراحل عملیاتی (نیازمند ادمین شبکه)

1. وب‌اپ را روی یک دامنه HTTPS مستقر کنید و `SECRET_KEY` و `RADIUS_BRIDGE_SECRET` قوی و اختصاصی قرار دهید. محیط تست و `DEMO_MODE` را روی سرور عمومی فعال نکنید.
2. یک سرور FreeRADIUS در شبکه مدیریتی جدا، یا پشت تونل امن بین روتر و سرور، نصب و پیکربندی کنید؛ MikroTik کلاینت RADIUS است.
3. پل احراز هویت برای سرویس RADIUS باید `POST /api/integrations/radius/check` را با `X-Radius-Secret` و JSON `{"username":"kh-1","password":"..."}` فراخوانی کند. پاسخ `{"allowed":true/false,"session_timeout":3600,"rate_limit":"10M/10M"}` است. این **APIِ آداپتور** آماده است؛ تبدیل صحیح این نتیجه به `Access-Accept`/`Access-Reject` و `Session-Timeout`/`Mikrotik-Rate-Limit` در FreeRADIUS باید در محیط واقعی راه‌اندازی و تست شود. این پروژه فایل تنظیمات تست‌نشده FreeRADIUS را به‌عنوان راه‌حل آماده ارائه نمی‌کند.
4. روی روتر، آدرس سرور RADIUS و shared secret را مشخص کنید (مقادیر صرفاً نمونه‌اند):

```routeros
/radius add service=hotspot address=10.10.10.2 secret="REPLACE_WITH_LONG_RADIUS_SHARED_SECRET" authentication-port=1812 accounting-port=1813
/ip hotspot profile set [find name="hsprof1"] use-radius=yes
```

5. **پیش‌نیاز بسیار مهم:** اگر Captive Portal رمز عبور را برای PAP می‌فرستد، صفحه Login حتماً باید به‌صورت HTTPS و با گواهی معتبر روی HotSpot اجرا شود؛ ارسال رمز از `http-pap` روی HTTP ناامن است. مطابق نسخه RouterOS، profile `login-by=https` و `ssl-certificate` را بررسی کنید. اگر از `http-chap` استفاده می‌کنید، طرح احراز هویت bridge فعلی که نیازمند گذرواژه خام برای بررسی هش است کافی نیست و باید روش اعتبارسنجی مناسب CHAP پیاده شود.
6. فایل `login.html` و `status.html` را پس از تطبیق با تنظیمات و نسخه RouterOS در پوشه HotSpot روتر آپلود کنید. در `login.html` آدرس `https://REPLACE_WITH_MEMBER_APP_DOMAIN/` را با دامنه واقعی جایگزین کنید و دامنه/آدرس‌های مورد نیازش را در Walled Garden مجاز کنید تا اعضا قبل از اتصال اینترنت بتوانند اعتبارنامه شبکه دریافت کنند.
7. برای نمایش مصرف اینترنت و قطع فوری اتصال عضو تعلیق‌شده، **RADIUS Accounting و CoA/Disconnect** باید جداگانه اضافه شود. نسخه حاضر نه مصرف واقعی را نمایش می‌دهد و نه نشست روتر را از راه دور قطع می‌کند.
8. قبل از راه‌اندازی، با دو کاربر واقعی روی گوشی Android و iOS، ورود HotSpot، قطع اتصال، تغییر رمز، انقضای عضویت، مسیر Walled Garden و امکان ورود بیرون مجموعه را تست کنید.

## نکته امنیتی

سرور RADIUS و endpoint مربوط به bridge نباید بدون محدودیت به اینترنت عمومی در دسترس باشند. استفاده از VPN/شبکه خصوصی، TLS داخلی، نگهداری امن کلیدها و محدودیت IP ضروری است. از کاربرهای `HotSpot Users` برای اعضای خانه خلاق استفاده نمی‌شود؛ sessionهایی که روی روتر در Active دیده می‌شوند، طبیعی‌اند.

مستندات مرجع: https://manual.mikrotik.com/docs/authentication-authorization-accounting/hotspot-captive-portal/ و https://manual.mikrotik.com/docs/authentication-authorization-accounting/radius/
