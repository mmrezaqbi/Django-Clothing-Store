"""
Starter rows of the return policy page, and the footer "Returns and Exchanges" placeholder now points to it.

Rows that promise something (time limit, exceptions) are created switched off: the shop owner decides them.
"""
from django.db import migrations

LANGS = ("fa", "en", "ar")

CARDS = [  # icon, title, text
    ("bi-shield-check", ("بررسی درخواست", "Request review", "مراجعة الطلب"),
     ("هر درخواست مرجوعی توسط پشتیبانی بررسی می‌شود.", "Our support team reviews every return request.", "يراجع فريق الدعم كل طلب إرجاع.")),
    ("bi-clock-history", ("بازپرداخت", "Refunds", "استرداد المبلغ"),
     ("پس از دریافت و بررسی کالا، دربارهٔ بازپرداخت به شما خبر می‌دهیم.", "We will tell you about your refund once we have received and checked the item.", "نبلغك بشأن استرداد المبلغ بعد استلام المنتج وفحصه.")),
    ("bi-arrow-repeat", ("تعویض", "Exchange", "الاستبدال"),
     ("برای تعویض سایز یا رنگ با پشتیبانی هماهنگ کنید.", "Contact support about exchanging a size or colour.", "تواصل مع الدعم لاستبدال المقاس أو اللون.")),
]
REQUIREMENTS = [  # title, text, active
    (("استفاده‌نشده و شسته‌نشده", "Unworn and unwashed", "غير ملبوس وغير مغسول"),
     ("کالا در وضعیت اولیه باشد.", "The item is in its original condition.", "المنتج بحالته الأصلية."), True),
    (("بسته‌بندی اصلی", "Original packaging", "التغليف الأصلي"),
     ("همراه برچسب‌ها و بسته‌بندی.", "With all tags and packaging.", "مع جميع البطاقات والتغليف."), True),
    (("اثبات خرید", "Proof of purchase", "إثبات الشراء"),
     ("شمارهٔ سفارش را داشته باشید.", "Have your order number ready.", "جهّز رقم طلبك."), True),
    (("در مهلت مقرر", "Within the return window", "ضمن مهلة الإرجاع"),
     ("مهلت را از تاریخ تحویل حساب کنید.", "Counted from the delivery date.", "تُحسب من تاريخ التسليم."), False),
]
EXCEPTIONS = [  # icon, title (all switched off)
    ("bi-bag", ("لباس زیر", "Intimate items", "الملابس الداخلية")),
    ("bi-box-seam", ("محصولات سفارشی", "Custom products", "منتجات حسب الطلب")),
    ("bi-tag", ("کالاهای حراجی", "Sale items", "منتجات التخفيضات")),
]
STEPS = [
    (("تماس با پشتیبانی", "Contact support", "تواصل مع الدعم"),
     ("شمارهٔ سفارش و دلیل مرجوعی را اعلام کنید.", "Tell us your order number and the reason.", "أخبرنا برقم الطلب وسبب الإرجاع.")),
    (("بسته‌بندی کالا", "Pack the item", "غلّف المنتج"),
     ("کالا را با دقت بسته‌بندی کنید.", "Pack it securely, in the original packaging if possible.", "غلّفه بإحكام، بالتغليف الأصلي إن أمكن.")),
    (("ارسال کالا", "Send it back", "أرسل المنتج"),
     ("طبق راهنمای پشتیبانی ارسال کنید.", "Send it as our support team instructs.", "أرسله وفق تعليمات فريق الدعم.")),
    (("بررسی و نتیجه", "Check and result", "الفحص والنتيجة"),
     ("پس از بررسی، نتیجه را به شما اعلام می‌کنیم.", "We check the item and tell you the result.", "نفحص المنتج ونبلغك بالنتيجة.")),
]
FAQS = [
    (("می‌توانم فقط بخشی از سفارش را مرجوع کنم؟", "Can I return part of my order?", "هل يمكنني إرجاع جزء من طلبي؟"),
     ("برای مرجوع کردن بخشی از سفارش با پشتیبانی تماس بگیرید.", "Contact support about returning part of an order.", "تواصل مع الدعم بشأن إرجاع جزء من الطلب.")),
    (("می‌توانم سایز کالا را عوض کنم؟", "Can I exchange for a different size?", "هل يمكنني استبدال المقاس؟"),
     ("تعویض به موجود بودن سایز موردنظر بستگی دارد؛ با پشتیبانی هماهنگ کنید.", "An exchange depends on the size being in stock; please contact support.", "يعتمد الاستبدال على توفر المقاس؛ يرجى التواصل مع الدعم.")),
]


def _texts(base, values):
    return {f"{base}_{lang}": value for lang, value in zip(LANGS, values)}


def forwards(apps, schema_editor):
    db = schema_editor.connection.alias

    def add(name, **fields):
        apps.get_model("dashboard", name).objects.using(db).create(**fields)

    page, created = apps.get_model("dashboard", "ReturnPage").objects.using(db).get_or_create(pk=1)
    if created:
        for i, (icon, title, text) in enumerate(CARDS):
            add("ReturnCard", page=page, order=i, icon=icon, **_texts("title", title), **_texts("text", text))
        for i, (title, text, active) in enumerate(REQUIREMENTS):
            add("ReturnRequirement", page=page, order=i, is_active=active, **_texts("title", title), **_texts("text", text))
        for i, (icon, title) in enumerate(EXCEPTIONS):
            add("ReturnException", page=page, order=i, is_active=False, icon=icon, **_texts("title", title))
        for i, (title, text) in enumerate(STEPS):
            add("ReturnStep", page=page, order=i, **_texts("title", title), **_texts("text", text))
        for i, (question, answer) in enumerate(FAQS):
            add("ReturnFaq", page=page, order=i, **_texts("question", question), **_texts("answer", answer))
    # only the untouched placeholder made by seed_panel; a link the owner has set is left alone
    apps.get_model("dashboard", "MenuItem").objects.using(db).filter(
        place="footer", title_en="Returns and Exchanges", url="#").update(url="return_policy", is_active=True)


class Migration(migrations.Migration):
    dependencies = [("dashboard", "0012_return_page")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
