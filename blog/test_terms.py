from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from dashboard.models import TermsPage


class TermsPageTests(TestCase):
    def test_opens_in_every_language_with_active_sections_only(self):
        for lang, shown, hidden in (("fa", "پذیرش قوانین", "قانون حاکم"), ("en", "Agreement to Terms", "Governing Law"),
                                    ("ar", "الموافقة على الشروط", "القانون الحاكم")):
            response = self.client.get(f"/{lang}/terms/")
            self.assertContains(response, shown)
            self.assertNotContains(response, hidden)
            self.assertNotContains(response, 'class="last-updated"')

    def test_sitemap_and_noindex(self):
        self.assertContains(self.client.get("/sitemap.xml"), "/fa/terms/")
        TermsPage.objects.update(noindex=True)
        self.assertNotContains(self.client.get("/sitemap.xml"), "/fa/terms/")

    def test_registration_form_links_to_the_terms(self):
        for lang in ("fa", "en", "ar"):
            self.assertContains(self.client.get(f"/{lang}/accounts/register/?method=email"), f'href="/{lang}/terms/"')

    def test_panel_screen_saves(self):
        self.client.force_login(get_user_model().objects.create_superuser("boss", "b@example.com", "x-Pass-12345"))
        url = reverse("dashboard:edit", args=["terms", TermsPage.load().pk])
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
        data["last_updated"] = "2026-12-23"
        data["inl0-0-title_fa"] = "بخش تازه"
        self.assertRedirects(self.client.post(url, data), url)
        response = self.client.get("/fa/terms/")
        self.assertContains(response, "بخش تازه")
        self.assertContains(response, 'class="last-updated"')
