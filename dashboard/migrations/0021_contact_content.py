"""Footer and header links to the contact page, and the privacy text now mentions the messages of its form."""
from django.db import migrations

TITLE = {"title_fa": "تماس با ما", "title_en": "Contact Us", "title_ar": "اتصل بنا"}
# the starter line of the privacy page (0017) -> the same line followed by the new one
ADDED = {"items_fa": "پیام‌هایی که از فرم تماس می‌فرستید", "items_en": "Messages you send through the contact form",
         "items_ar": "الرسائل التي ترسلها عبر نموذج الاتصال"}


def forwards(apps, schema_editor):
    db = schema_editor.connection.alias
    model = lambda name: apps.get_model("dashboard", name).objects.using(db)
    model("ContactPage").get_or_create(pk=1)
    # the placeholder of seed_panel in the header menu; a link the owner has set is left alone
    model("MenuItem").filter(place="header", title_en="Contact", url="#").update(url="contact", is_active=True)
    column = model("FooterColumn").filter(title_en="Support").first()
    if column and not model("MenuItem").filter(place="footer", url="contact").exists():
        last = model("MenuItem").filter(column=column).order_by("-order").first()
        model("MenuItem").create(place="footer", column=column, url="contact", order=last.order + 1 if last else 0, **TITLE)
    card = model("PrivacyCard").filter(title_en="Information We Store").first()
    if card:
        for field, line in ADDED.items():
            text = getattr(card, field)
            if text and line not in text:
                setattr(card, field, f"{text}\n{line}")
        card.save(using=db)


class Migration(migrations.Migration):
    dependencies = [("dashboard", "0020_contact_page")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
