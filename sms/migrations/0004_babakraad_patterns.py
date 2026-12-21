from django.db import migrations

# The approved patterns of the panel. The placeholders, in order of appearance, are {0}, {1}, ... of the pattern.
PATTERNS = {
    "order_placed": ("625075", "{name} عزیز، سفارش شما با شمارهٔ {number} ثبت شد. مبلغ: {total}. نام سایت: {site}"),
    "order_paid": ("625076", "{name} عزیز، پرداخت سفارش {number} با موفقیت انجام شد. سپاس از خرید شما. سفارش: {number}"),
    "order_processing": ("625077", "{name} عزیز، سفارش {number} در حال آماده‌سازی است. شماره سفارش: {number}"),
    "order_cancelled": ("625078", "{name} عزیز، سفارش {number} لغو شد. شماره سفارش: {number}"),
}
VERIFY_BODY_ID = "625061"


def apply(apps, schema_editor):
    SmsTemplate = apps.get_model("sms", "SmsTemplate")
    for event, (body_id, text) in PATTERNS.items():
        SmsTemplate.objects.filter(event=event, body_id="").update(body_id=body_id, text=text)
    SmsSettings = apps.get_model("sms", "SmsSettings")
    SmsSettings.objects.get_or_create(pk=1)
    SmsSettings.objects.filter(pk=1, verify_body_id="").update(verify_body_id=VERIFY_BODY_ID)


class Migration(migrations.Migration):
    dependencies = [("sms", "0003_verify_body_id")]
    operations = [migrations.RunPython(apply, migrations.RunPython.noop)]
