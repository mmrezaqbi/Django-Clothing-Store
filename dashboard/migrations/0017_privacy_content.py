"""
Starter text of the privacy page, written after what the shop's code really stores, and the footer "Privacy"
placeholder now points to it. The children's age rule is created switched off: the shop owner decides it.
"""
from django.db import migrations

LANGS = ("fa", "en", "ar")

BADGES = [
    ("bi-shield-check", ("حفاظت از داده", "Data Protection", "حماية البيانات")),
    ("bi-person-lock", ("حساب رمزدار", "Protected Account", "حساب محمي")),
]
CARDS = [  # icon, title, items
    ("bi-collection", ("اطلاعاتی که ذخیره می‌کنیم", "Information We Store", "المعلومات التي نخزنها"),
     ("نام، ایمیل و شمارهٔ موبایل\nنشانی‌ها و اطلاعات سفارش\nنشانی IP در تلاش‌های ورود و ارسال کد تأیید\nاطلاعات تراکنش، مانند کد پیگیری و شمارهٔ کارتی که درگاه برمی‌گرداند\nصفحه‌های بازدیدشده، نوع دستگاه و مرورگر\nمنبع ورود به سایت (مثلاً لینک تبلیغاتی)",
      "Name, e-mail and mobile number\nAddresses and order details\nIP address of sign-in attempts and verification codes\nPayment details such as the reference number and the card number returned by the gateway\nPages viewed, device type and browser\nHow you reached the site (for example an advertising link)",
      "الاسم والبريد الإلكتروني ورقم الجوال\nالعناوين وتفاصيل الطلبات\nعنوان IP لمحاولات الدخول ورموز التحقق\nبيانات الدفع مثل رقم المرجع ورقم البطاقة الذي تعيده البوابة\nالصفحات المعروضة ونوع الجهاز والمتصفح\nكيفية وصولك إلى الموقع (مثل رابط إعلاني)")),
    ("bi-graph-up", ("کاربرد اطلاعات", "How We Use It", "كيف نستخدمها"),
     ("ثبت، پرداخت و ارسال سفارش\nمدیریت حساب کاربری\nاطلاع‌رسانی دربارهٔ سفارش\nجلوگیری از سوءاستفاده\nآمار بازدید و سنجش تبلیغات",
      "Placing, paying and delivering orders\nRunning your account\nUpdates about your order\nPreventing abuse\nVisit statistics and measuring advertising",
      "تسجيل الطلبات ودفعها وتوصيلها\nإدارة حسابك\nإشعارات حول طلبك\nمنع إساءة الاستخدام\nإحصاءات الزيارات وقياس الإعلانات")),
    ("bi-share", ("اشتراک‌گذاری", "Sharing", "المشاركة"),
     ("درگاه پرداخت، برای انجام پرداخت\nشرکت حمل، برای تحویل سفارش\nسرویس پیامک، برای ارسال کد و پیام\nگوگل، که فونت‌های سایت از سرورش بارگذاری می‌شود\nمراجع قانونی، در صورت الزام قانون",
      "The payment gateway, to take payments\nThe delivery company, to deliver orders\nThe SMS service, to send codes and messages\nGoogle, whose servers deliver the site's fonts\nAuthorities, when the law requires it",
      "بوابة الدفع لإتمام المدفوعات\nشركة الشحن لتوصيل الطلبات\nخدمة الرسائل القصيرة لإرسال الرموز والرسائل\nGoogle التي تُحمَّل خطوط الموقع من خوادمها\nالجهات الرسمية عندما يفرض القانون ذلك")),
]
MEASURES = [
    ("bi-fingerprint", ("گذرواژه", "Passwords", "كلمات المرور"),
     ("گذرواژه‌ها به صورت متن ساده ذخیره نمی‌شوند.", "Passwords are not stored as plain text.", "لا تُخزَّن كلمات المرور كنص عادي.")),
    ("bi-shield-lock", ("محدودیت تلاش ورود", "Sign-in Limits", "تقييد محاولات الدخول"),
     ("تلاش‌های ناموفق پیاپی برای ورود محدود می‌شود.", "Repeated failed sign-in attempts are limited.", "تُقيَّد محاولات الدخول الفاشلة المتكررة.")),
    ("bi-eye-slash", ("آمار بدون IP", "Statistics Without IP", "إحصاءات بلا IP"),
     ("در آمار بازدید، نشانی IP ذخیره نمی‌شود.", "Visit statistics do not store your IP address.", "لا تُخزَّن عناوين IP في إحصاءات الزيارات.")),
]
RIGHTS = [
    ("bi-eye", ("دسترسی", "Access", "الوصول"),
     ("مشخصات و سفارش‌ها را در حساب کاربری ببینید.", "See your details and orders in your account.", "اطّلع على بياناتك وطلباتك في حسابك.")),
    ("bi-pencil-square", ("ویرایش", "Correction", "التصحيح"),
     ("مشخصات و نشانی‌ها را ویرایش کنید.", "Edit your details and addresses.", "عدّل بياناتك وعناوينك.")),
    ("bi-trash", ("حذف حساب", "Account Deletion", "حذف الحساب"),
     ("می‌توانید حساب خود را حذف کنید؛ سابقهٔ سفارش‌ها نگه داشته می‌شود.", "You can delete your account; order records are kept.", "يمكنك حذف حسابك؛ مع الاحتفاظ بسجلات الطلبات.")),
]
NOTES = [  # title, text, active
    (("کوکی‌ها", "Cookies", "ملفات تعريف الارتباط"),
     ("برای ورود، سبد خرید، امنیت فرم‌ها، زبان و آمار بازدید از کوکی استفاده می‌کنیم. با مرورگر می‌توانید آن‌ها را مدیریت کنید.",
      "We use cookies for sign-in, the cart, form security, language and visit statistics. You can manage them in your browser.",
      "نستخدم ملفات تعريف الارتباط للدخول والسلة وأمان النماذج واللغة وإحصاءات الزيارات. يمكنك إدارتها من متصفحك."), True),
    (("تغییر این سیاست", "Policy Updates", "تحديثات السياسة"),
     ("ممکن است این سیاست تغییر کند؛ نسخهٔ تازه در همین صفحه منتشر می‌شود.", "This policy may change; the new version is published on this page.",
      "قد تتغير هذه السياسة، وتُنشر النسخة الجديدة في هذه الصفحة."), True),
    (("حریم خصوصی کودکان", "Children's Privacy", "خصوصية الأطفال"),
     ("خدمات ما برای کودکان زیر ۱۳ سال در نظر گرفته نشده است.", "Our services are not intended for children under 13.",
      "خدماتنا غير موجهة للأطفال دون 13 عاماً."), False),
]


def _texts(base, values):
    return {f"{base}_{lang}": value for lang, value in zip(LANGS, values)}


def forwards(apps, schema_editor):
    db = schema_editor.connection.alias

    def add(name, **fields):
        apps.get_model("dashboard", name).objects.using(db).create(**fields)

    page, created = apps.get_model("dashboard", "PrivacyPage").objects.using(db).get_or_create(pk=1)
    if created:
        for i, (icon, title) in enumerate(BADGES):
            add("PrivacyBadge", page=page, order=i, icon=icon, **_texts("title", title))
        for i, (icon, title, items) in enumerate(CARDS):
            add("PrivacyCard", page=page, order=i, icon=icon, **_texts("title", title), **_texts("items", items))
        for model, rows in (("PrivacyMeasure", MEASURES), ("PrivacyRight", RIGHTS)):
            for i, (icon, title, text) in enumerate(rows):
                add(model, page=page, order=i, icon=icon, **_texts("title", title), **_texts("text", text))
        for i, (title, text, active) in enumerate(NOTES):
            add("PrivacyNote", page=page, order=i, is_active=active, **_texts("title", title), **_texts("text", text))
    # only the untouched placeholder made by seed_panel; a link the owner has set is left alone
    apps.get_model("dashboard", "MenuItem").objects.using(db).filter(place="legal", title_en="Privacy", url="#").update(
        url="privacy", is_active=True)


class Migration(migrations.Migration):
    dependencies = [("dashboard", "0016_privacy_page")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
