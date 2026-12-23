from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from dashboard.models import ReturnException, ReturnPage


class ReturnPolicyTests(TestCase):
    def test_opens_in_every_language(self):
        for lang, text in (("fa", "تماس با پشتیبانی"), ("en", "Contact support"), ("ar", "تواصل مع الدعم")):
            self.assertContains(self.client.get(f"/{lang}/return-policy/"), text)

    def test_promises_appear_only_after_the_owner_sets_them(self):
        response = self.client.get("/en/return-policy/")
        self.assertNotContains(response, "return-period-box")
        self.assertNotContains(response, "exceptions-box")
        ReturnPage.objects.update(return_days=7)
        ReturnException.objects.update(is_active=True)
        response = self.client.get("/en/return-policy/")
        self.assertContains(response, '<span class="days">7</span>')
        self.assertContains(response, "Intimate items")

    def test_sitemap_and_noindex(self):
        self.assertContains(self.client.get("/sitemap.xml"), "/fa/return-policy/")
        ReturnPage.objects.update(noindex=True)
        self.assertNotContains(self.client.get("/sitemap.xml"), "/fa/return-policy/")

    def test_panel_screen_saves(self):
        self.client.force_login(get_user_model().objects.create_superuser("boss", "b@example.com", "x-Pass-12345"))
        url = reverse("dashboard:edit", args=["return-policy", ReturnPage.load().pk])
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
        data["return_days"] = "10"
        self.assertRedirects(self.client.post(url, data), url)
        self.assertContains(self.client.get("/fa/return-policy/"), '<span class="days">10</span>')
