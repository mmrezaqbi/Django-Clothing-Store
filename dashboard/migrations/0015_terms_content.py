"""
Draft sections of the terms page, and the footer "Terms" placeholder now points to it.

Clauses that bind customers heavily or depend on the country are created switched off: the shop owner decides them.
"""
from django.db import migrations

LANGS = ("fa", "en", "ar")

# (title, text, active, extra {field: (fa, en, ar)}, styles)
SECTIONS = [
    (("پذیرش قوانین", "Agreement to Terms", "الموافقة على الشروط"),
     ("استفاده از سایت به معنی پذیرش این قوانین است.", "By using this site you agree to these terms.", "استخدامك للموقع يعني موافقتك على هذه الشروط."), True, {}, {}),
    (("مالکیت محتوا", "Intellectual Property", "الملكية الفكرية"),
     ("محتوای سایت متعلق به فروشگاه یا صاحبان آن است.", "The content of this site belongs to the shop or its respective owners.", "محتوى الموقع ملك للمتجر أو لأصحابه."), True,
     {"items": ("کپی یا بازنشر محتوا بدون اجازه مجاز نیست.", "Do not copy or republish content without permission.", "لا يجوز نسخ المحتوى أو إعادة نشره دون إذن.")}, {}),
    (("حساب کاربری", "User Accounts", "حسابات المستخدمين"),
     ("هنگام ساخت حساب، اطلاعات درست و کامل وارد کنید.", "Give accurate and complete information when you create an account.", "أدخل معلومات صحيحة وكاملة عند إنشاء الحساب."), True,
     {"note": ("نگهداری از گذرواژه و فعالیت‌های حساب بر عهدهٔ شماست.", "You are responsible for your password and the activity on your account.", "أنت مسؤول عن كلمة المرور وعن النشاط في حسابك.")},
     {"note_style": "alert"}),
    (("فعالیت‌های ممنوع", "Prohibited Activities", "الأنشطة المحظورة"),
     ("این کارها در سایت مجاز نیست:", "The following are not allowed on this site:", "لا يُسمح بما يلي في الموقع:"), True,
     {"items": ("جمع‌آوری خودکار داده‌ها\nانتشار محتوای مخرب\nنمایش سایت داخل قاب بدون اجازه\nتلاش برای دسترسی غیرمجاز",
                "Automated data collection\nPublishing malicious content\nFraming the site without permission\nAttempting unauthorized access",
                "جمع البيانات آلياً\nنشر محتوى ضار\nعرض الموقع داخل إطار دون إذن\nمحاولة الوصول غير المصرح به")},
     {"list_style": "prohibited"}),
    (("سلب مسئولیت", "Disclaimers", "إخلاء المسؤولية"),
     ("موارد زیر تضمین نمی‌شود:", "We do not guarantee that:", "لا نضمن ما يلي:"), False,
     {"items": ("سایت بدون وقفه و خطا باشد\nهمهٔ خطاها اصلاح شوند", "The site will be uninterrupted or error-free\nEvery error will be corrected",
                "أن يعمل الموقع دون انقطاع أو أخطاء\nأن تُصحَّح جميع الأخطاء")}, {"list_style": "box"}),
    (("محدودیت مسئولیت", "Limitation of Liability", "حدود المسؤولية"),
     ("تا حدی که قانون اجازه می‌دهد، فروشگاه مسئول خسارت‌های غیرمستقیم ناشی از استفاده از سایت نیست.",
      "As far as the law allows, the shop is not liable for indirect damages arising from use of the site.",
      "بالقدر الذي يسمح به القانون، لا يتحمل المتجر الأضرار غير المباشرة الناتجة عن استخدام الموقع."), False, {}, {}),
    (("تعلیق حساب", "Termination", "إنهاء الحساب"),
     ("در صورت نقض این قوانین ممکن است حساب کاربری تعلیق شود.", "An account may be suspended if these terms are broken.", "قد يُعلَّق الحساب عند مخالفة هذه الشروط."), False, {}, {}),
    (("قانون حاکم", "Governing Law", "القانون الحاكم"),
     ("این قوانین تابع قوانین کشور محل فعالیت فروشگاه است.", "These terms are governed by the laws of the country where the shop operates.",
      "تخضع هذه الشروط لقوانين البلد الذي يعمل فيه المتجر."), False, {}, {}),
    (("تغییر قوانین", "Changes to Terms", "تغيير الشروط"),
     ("ممکن است این قوانین تغییر کند؛ نسخهٔ تازه در همین صفحه منتشر می‌شود.", "These terms may change; the new version is published on this page.",
      "قد تتغير هذه الشروط، وتُنشر النسخة الجديدة في هذه الصفحة."), True, {}, {}),
]


def _texts(base, values):
    return {f"{base}_{lang}": value for lang, value in zip(LANGS, values)}


def forwards(apps, schema_editor):
    db = schema_editor.connection.alias
    page, created = apps.get_model("dashboard", "TermsPage").objects.using(db).get_or_create(pk=1)
    if created:
        for order, (title, text, active, extra, styles) in enumerate(SECTIONS):
            fields = {**_texts("title", title), **_texts("text", text), **styles}
            for name, values in extra.items():
                fields.update(_texts(name, values))
            apps.get_model("dashboard", "TermsSection").objects.using(db).create(
                page=page, order=order, is_active=active, **fields)
    # only the untouched placeholder made by seed_panel; a link the owner has set is left alone
    apps.get_model("dashboard", "MenuItem").objects.using(db).filter(place="legal", title_en="Terms", url="#").update(
        url="terms", is_active=True)


class Migration(migrations.Migration):
    dependencies = [("dashboard", "0014_terms_page")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
