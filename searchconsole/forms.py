import re

from django import forms

from .client import SearchConsoleError, read_account

SITE = re.compile(r"^(sc-domain:[a-z0-9.\-]+|https?://[^\s]+/)$", re.I)


class ConnectionForm(forms.Form):
    site_url = forms.CharField(label="آدرس Property", max_length=300, required=False)
    key_file = forms.FileField(label="فایل کلید (JSON)", required=False)
    proxy_url = forms.CharField(label="پروکسی (اختیاری)", max_length=500, required=False,
                                widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    clear_proxy = forms.BooleanField(label="حذف پروکسی ذخیره‌شده", required=False)
    clear_key = forms.BooleanField(label="حذف کلید ذخیره‌شده", required=False)
    auto_sync = forms.BooleanField(label="دریافت خودکار روزانه", required=False)

    def clean_site_url(self):
        value = self.cleaned_data["site_url"].strip()
        if value.startswith(("http://", "https://")) and not value.endswith("/"):
            value += "/"
        if value and not SITE.match(value):
            raise forms.ValidationError("به شکل sc-domain:example.com یا https://example.com/ بنویسید.")
        return value

    def clean_key_file(self):
        upload = self.cleaned_data.get("key_file")
        if not upload:
            return None
        try:
            if upload.size > 15000:
                raise ValueError
            text = upload.read().decode("utf-8-sig")
            email, _key = read_account(text)
        except (ValueError, SearchConsoleError):
            raise forms.ValidationError("این فایل، کلید JSON حساب سرویس گوگل نیست.")
        return text, email

    def clean_proxy_url(self):
        value = self.cleaned_data["proxy_url"].strip()
        if value and not re.match(r"^https?://\S+$", value):
            raise forms.ValidationError("پروکسی باید با http:// یا https:// شروع شود.")
        return value
