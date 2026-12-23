from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from dashboard.models import SiteSettings, SupportFaq, SupportPage, SupportTopic


class SupportPageTests(TestCase):
    def url(self, lang="fa"):
        with translation.override(lang):
            return reverse("support")

    def test_opens_in_every_language_with_the_starter_rows(self):
        for lang, title in (("fa", "حساب کاربری"), ("en", "Your Account"), ("ar", "حسابك")):
            self.assertContains(self.client.get(self.url(lang)), title)

    def test_contact_cards_follow_the_settings(self):
        site = SiteSettings.load()
        site.phone, site.email = "021 1234", "shop@example.com"
        site.save()
        response = self.client.get(self.url())
        self.assertContains(response, 'href="tel:0211234"')
        self.assertContains(response, 'href="mailto:shop@example.com"')
        self.assertNotContains(response, "bi-chat-text")        # no chat link yet

        page = SupportPage.load()
        page.phone, page.show_email, page.chat_url = "099", False, "https://t.me/example"
        page.save()
        response = self.client.get(self.url())
        self.assertContains(response, 'href="tel:099"')
        self.assertNotContains(response, "mailto:shop@example.com\" class=\"action-button")
        self.assertContains(response, 'href="https://t.me/example"')

    def test_hidden_rows_sections_and_unsafe_links_are_not_shown(self):
        SupportFaq.objects.update(is_active=False)
        SupportTopic.objects.update(url="javascript:alert(1)")
        page = SupportPage.load()
        page.show_resources, page.chat_url = False, "javascript:alert(2)"
        page.save()
        response = self.client.get(self.url())
        self.assertNotContains(response, "javascript:alert")
        self.assertNotContains(response, 'class="faq-item"')
        self.assertNotContains(response, 'class="resource-link"')

    def test_noindex_leaves_the_sitemap(self):
        self.assertContains(self.client.get("/sitemap.xml"), "/fa/support/")
        SupportPage.objects.update(noindex=True)
        self.assertNotContains(self.client.get("/sitemap.xml"), "/fa/support/")
        self.assertContains(self.client.get(self.url()), "noindex, nofollow")


class SupportPanelTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        self.client.force_login(get_user_model().objects.create_superuser("boss", "b@example.com", "x-Pass-12345"))
        self.url = reverse("dashboard:edit", args=["support", SupportPage.load().pk])

    def test_screen_opens(self):
        response = self.client.get(self.url)
        self.assertContains(response, "صفحهٔ پشتیبانی")
        self.assertContains(response, "link-picker")

    def test_saving_the_screen_changes_the_page(self):
        response = self.client.get(self.url)
        data = {}
        forms = [response.context["form"]]
        for s in response.context["sets"]:
            forms += [s["fs"].management_form, *s["fs"].forms]
        for form in forms:
            for bound in form:
                value = bound.value()
                if value is not None and value is not False and bound.name != "og_image":
                    data[bound.html_name] = value
        data["title_fa"] = "کمک می‌خواهید؟"
        data["inl2-0-answer_fa"] = "پاسخ تازه"
        self.assertRedirects(self.client.post(self.url, data), self.url)
        page = self.client.get("/fa/support/")
        self.assertContains(page, "کمک می‌خواهید؟")
        self.assertContains(page, "پاسخ تازه")
