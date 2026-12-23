from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from dashboard.models import FaqPage, FaqQuestion


class FaqPageTests(TestCase):
    def test_opens_in_every_language(self):
        for lang, text in (("fa", "چطور سفارشم را پیگیری کنم؟"), ("en", "How do I track my order?"), ("ar", "كيف أتتبع طلبي؟")):
            response = self.client.get(f"/{lang}/faq/")
            self.assertContains(response, text)
            self.assertContains(response, f'href="/{lang}/support/"')

    def test_hidden_questions_card_and_sitemap(self):
        self.assertContains(self.client.get("/sitemap.xml"), "/fa/faq/")
        FaqQuestion.objects.update(is_active=False)
        FaqPage.objects.update(show_contact=False, noindex=True)
        response = self.client.get("/en/faq/")
        self.assertContains(response, "No questions have been added yet.")
        self.assertNotContains(response, 'class="faq-card"')
        self.assertNotContains(self.client.get("/sitemap.xml"), "/fa/faq/")

    def test_panel_screen_saves(self):
        self.client.force_login(get_user_model().objects.create_superuser("boss", "b@example.com", "x-Pass-12345"))
        url = reverse("dashboard:edit", args=["faq", FaqPage.load().pk])
        response = self.client.get(url)
        forms = [response.context["form"]]
        for s in response.context["sets"]:
            forms += [s["fs"].management_form, *s["fs"].forms]
        data = {}
        for form in forms:
            for bound in form:
                value = bound.value()
                if value is not None and value is not False and bound.name != "og_image":
                    data[bound.html_name] = value
        data["inl0-0-question_fa"] = "پرسش تازه"
        self.assertRedirects(self.client.post(url, data), url)
        self.assertContains(self.client.get("/fa/faq/"), "پرسش تازه")
