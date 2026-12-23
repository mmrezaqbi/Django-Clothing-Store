"""The form of the contact page (templates/contact.html)."""
from django import forms
from django.utils.translation import gettext_lazy as _

from dashboard.models import ContactMessage


class ContactForm(forms.ModelForm):
    # hidden from people; a bot that fills every box gives itself away
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))

    class Meta:
        model = ContactMessage
        fields = ("name", "email", "subject", "message")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        placeholders = {"name": _("Your Name"), "email": _("Email Address"), "subject": _("Subject"),
                        "message": _("Write your message...")}
        for name, placeholder in placeholders.items():
            self.fields[name].widget.attrs.update({"class": "form-control", "placeholder": placeholder,
                                                   "aria-label": placeholder})
