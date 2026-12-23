"""Starter rows of the support page, and the footer "Help Center" placeholder now points to it."""
from django.db import migrations

TOPICS = [  # icon, url, (title fa/en/ar), (items fa/en/ar)
    ("bi-box-seam", "accounts:account",
     ("سفارش‌ها و ارسال", "Orders and Shipping", "الطلبات والشحن"),
     ("پیگیری سفارش\nسابقهٔ سفارش‌ها", "Track your order\nOrder history", "تتبع الطلب\nسجل الطلبات")),
    ("bi-bag-heart", "shop:list",
     ("خرید و محصولات", "Shopping and Products", "التسوق والمنتجات"),
     ("سایز و رنگ\nموجودی محصولات", "Sizes and colours\nProduct availability", "المقاسات والألوان\nتوفر المنتجات")),
    ("bi-person-gear", "accounts:account",
     ("حساب کاربری", "Your Account", "حسابك"),
     ("مشخصات حساب\nآدرس‌ها", "Profile details\nAddresses", "بيانات الحساب\nالعناوين")),
]
RESOURCES = [
    ("bi-book", "article_list", ("مقالات", "Articles", "المقالات"),
     ("راهنماها و مطالب فروشگاه", "Guides and news from the shop", "أدلة وأخبار المتجر")),
]
FAQS = [
    (("چطور سفارشم را پیگیری کنم؟", "How do I track my order?", "كيف أتتبع طلبي؟"),
     ("وارد حساب کاربری خود شوید و بخش سفارش‌ها را باز کنید تا وضعیت سفارش را ببینید.",
      "Sign in and open the orders section of your account to see the status of your order.",
      "سجّل الدخول وافتح قسم الطلبات في حسابك لمعرفة حالة طلبك.")),
]
LANGS = ("fa", "en", "ar")


def _texts(base, values):
    return {f"{base}_{lang}": value for lang, value in zip(LANGS, values)}


def forwards(apps, schema_editor):
    db = schema_editor.connection.alias
    model = lambda name: apps.get_model("dashboard", name)
    page, created = model("SupportPage").objects.using(db).get_or_create(pk=1)
    if created:
        for order, (icon, url, title, items) in enumerate(TOPICS):
            model("SupportTopic").objects.using(db).create(
                page=page, icon=icon, url=url, order=order, **_texts("title", title), **_texts("items", items))
        for order, (icon, url, title, text) in enumerate(RESOURCES):
            model("SupportResource").objects.using(db).create(
                page=page, icon=icon, url=url, order=order, **_texts("title", title), **_texts("text", text))
        for order, (question, answer) in enumerate(FAQS):
            model("SupportFaq").objects.using(db).create(
                page=page, order=order, **_texts("question", question), **_texts("answer", answer))
    # only the untouched placeholder made by seed_panel; a link the owner has set is left alone
    model("MenuItem").objects.using(db).filter(place="footer", title_en="Help Center", url="#").update(
        url="support", is_active=True)


class Migration(migrations.Migration):
    dependencies = [("dashboard", "0010_support_page")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
