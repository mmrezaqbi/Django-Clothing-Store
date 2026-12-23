from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from dashboard.models import ContactMessage, ContactPage

DATA = {"name": "Sara", "email": "sara@example.com", "subject": "Size", "message": "line one\n<script>x</script>"}


class ContactPageTests(TestCase):
    def test_opens_and_sends_in_every_language(self):
        for lang in ("fa", "en", "ar"):
            url = f"/{lang}/contact/"
            self.assertContains(self.client.get(url), "csrfmiddlewaretoken")
            self.assertRedirects(self.client.post(url, DATA), url, fetch_redirect_response=False)
            self.assertContains(self.client.get(url), "alert-success")
            self.assertNotContains(self.client.get(url), "alert-success")
        self.assertEqual(list(ContactMessage.objects.order_by("pk").values_list("language", flat=True)), ["fa", "en", "ar"])
        self.assertNotIn("127.0.0.1", ContactMessage.objects.first().sender_key)

    def test_bots_invalid_input_and_floods_are_not_stored(self):
        self.client.post("/en/contact/", {**DATA, "website": "http://spam"})
        self.client.post("/en/contact/", {**DATA, "email": "nope"})
        self.assertEqual(ContactMessage.objects.count(), 0)
        for _ in range(7):
            response = self.client.post("/en/contact/", DATA)
        self.assertEqual(ContactMessage.objects.count(), 5)
        self.assertContains(response, "try again later")

    def test_hidden_form_takes_nothing_and_map_is_optional(self):
        self.assertNotContains(self.client.get("/en/contact/"), "<iframe")
        ContactPage.load()
        ContactPage.objects.update(map_url="https://www.google.com/maps/embed?pb=1", show_form=False)
        self.assertContains(self.client.get("/en/contact/"), "<iframe")
        self.client.post("/en/contact/", DATA)
        self.assertEqual(ContactMessage.objects.count(), 0)

    def test_messages_are_read_in_the_panel(self):
        self.client.post("/en/contact/", DATA)
        self.client.force_login(get_user_model().objects.create_superuser("boss", "b@example.com", "x-Pass-12345"))
        message = ContactMessage.objects.get()
        self.assertContains(self.client.get(reverse("dashboard:list", args=["contact-messages"])), "sara@example.com")
        page = self.client.get(reverse("dashboard:edit", args=["contact-messages", message.pk]))
        self.assertContains(page, "&lt;script&gt;")
        self.client.post(reverse("dashboard:quick", args=["contact-messages", message.pk, "status", "read"]))
        message.refresh_from_db()
        self.assertEqual(message.status, "read")
        self.assertEqual(self.client.get(reverse("dashboard:home")).status_code, 200)
        self.assertEqual(self.client.get(reverse("dashboard:edit", args=["contact", ContactPage.load().pk])).status_code, 200)
