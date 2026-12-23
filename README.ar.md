# 📦 web2apk

حوّل مشروع HTML / CSS / JavaScript إلى تطبيق أندرويد APK من هاتفك داخل Termux.

[English](README.md)

<img src="docs/screenshot-ar.png" alt="واجهة الأداة" width="300">

## التثبيت

نزّل Termux من F-Droid أو GitHub، ثم الصق هذا الأمر:

```bash
pkg install -y git && git clone https://github.com/troma5551/web2apk && bash web2apk/install.sh
```

## الاستخدام

1. اكتب `web2apk` فتفتح صفحة في المتصفح.
2. اختر المثال `hello` أو ارفع مشروعك بصيغة ZIP.
3. اضغط **بناء التطبيق** ثم **تنزيل APK** وافتح الملف.

يجب أن يحتوي مشروعك على `index.html`، وملف `icon.png` بجانبه يصبح أيقونة التطبيق.

## للتحديث

```bash
web2apk update
```

## مهم

- احفظ **نسخة احتياطية** من الصفحة، فبدون المفتاح لا يمكنك تحديث تطبيقاتك المثبتة.
- التشفير يمنع النسخ السهل فقط، فلا تضع كلمات مرور أو مفاتيح سرية في الكود.
- كود الخادم (PHP وPython وNode) لا يعمل داخل التطبيق.
- الأداة تنتج APK للتثبيت المباشر، ولا تنتج AAB الذي يطلبه Google Play.
