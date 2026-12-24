# امنیت امضای BatteryPro

- کلید امضای APK نباید در سورس، فایل ZIP، تاریخچه Git یا Artifact عمومی قرار بگیرد.
- کلید Release فقط در GitHub Actions Secrets نگهداری می‌شود و در زمان CI در مسیر موقت Runner نوشته می‌شود.
- برای جلوگیری از استفاده مجدد از کلید افشاشده قبلی، Workflow فقط این چهار Secret جدید را می‌پذیرد: `BP_RELEASE_KEYSTORE_BASE64`، `BP_RELEASE_STORE_PASSWORD`، `BP_RELEASE_KEY_ALIAS` و `BP_RELEASE_KEY_PASSWORD`.
- APK Debug با کلید پیش‌فرض Android ساخته می‌شود. APK Release فقط پس از ثبت هر چهار Secret جدید ساخته خواهد شد.
- کلید قدیمی موجود در بسته، در اجرای بعدی Workflow از `BatteryPro.zip` حذف می‌شود؛ با این حال نسخه‌های قدیمی Git و کلون‌های قبلی ممکن است همچنان آن را داشته باشند.
- تغییر کلید امضا ممکن است به نصب مجدد برای کاربران نسخه‌های امضاشده با کلید قبلی نیاز داشته باشد.
