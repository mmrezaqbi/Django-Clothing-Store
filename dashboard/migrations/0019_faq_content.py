"""Starter questions of the FAQ page, and a link to it in the footer "Support" column."""
from django.db import migrations

LANGS = ("fa", "en", "ar")
QUESTIONS = [
    (("چطور سفارشم را پیگیری کنم؟", "How do I track my order?", "كيف أتتبع طلبي؟"),
     ("وارد حساب کاربری خود شوید و بخش سفارش‌ها را باز کنید.", "Sign in and open the orders section of your account.",
      "سجّل الدخول وافتح قسم الطلبات في حسابك.")),
    (("سفارش‌های قبلی‌ام را کجا ببینم؟", "Where can I see my past orders?", "أين أرى طلباتي السابقة؟"),
     ("سابقهٔ سفارش‌ها در حساب کاربری شما دیده می‌شود.", "Your order history is shown in your account.", "يظهر سجل طلباتك في حسابك.")),
    (("سایز مناسب را چطور انتخاب کنم؟", "How do I choose the right size?", "كيف أختار المقاس المناسب؟"),
     ("در صفحهٔ محصول، سایزها و مشخصات را ببینید؛ اگر تردید داشتید با پشتیبانی تماس بگیرید.",
      "Check the sizes and details on the product page, and contact support if you are unsure.",
      "راجع المقاسات والتفاصيل في صفحة المنتج، وتواصل مع الدعم إن لم تكن متأكداً.")),
    (("چطور کالا را مرجوع کنم؟", "How do I return an item?", "كيف أرجع منتجاً؟"),
     ("صفحهٔ «مرجوعی و تعویض» را بخوانید و با پشتیبانی تماس بگیرید.", "Read the Returns and Exchanges page and contact support.",
      "اقرأ صفحة الإرجاع والاستبدال وتواصل مع الدعم.")),
]


def _texts(base, values):
    return {f"{base}_{lang}": value for lang, value in zip(LANGS, values)}


def forwards(apps, schema_editor):
    db = schema_editor.connection.alias
    model = lambda name: apps.get_model("dashboard", name).objects.using(db)
    page, created = model("FaqPage").get_or_create(pk=1)
    if created:
        for order, (question, answer) in enumerate(QUESTIONS):
            model("FaqQuestion").create(page=page, order=order, **_texts("question", question), **_texts("answer", answer))
    column = model("FooterColumn").filter(title_en="Support").first()
    if column and not model("MenuItem").filter(url="faq").exists():
        last = model("MenuItem").filter(column=column).order_by("-order").first()
        model("MenuItem").create(place="footer", column=column, url="faq", order=last.order + 1 if last else 0,
                                 **_texts("title", ("سؤالات متداول", "FAQ", "الأسئلة الشائعة")))


class Migration(migrations.Migration):
    dependencies = [("dashboard", "0018_faq_page")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
