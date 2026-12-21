from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from .models import SiteSettings


class ThemeColorTests(TestCase):
    def setUp(self):
        cache.clear()
        self.site = SiteSettings.load()

    def test_filled_colors_reach_the_page_and_bad_values_do_not(self):
        self.site.color_footer_bg = "#112233"
        self.site.color_header_bg = "red}</style>"
        self.assertEqual(self.site.theme_css, ".footer.dark-background{--background-color:#112233}")
        self.site.save()
        self.assertContains(self.client.get("/fa/"), "--background-color:#112233")

    def test_panel_form_shows_color_pickers(self):
        self.client.force_login(get_user_model().objects.create_superuser("admin", "a@example.com", "pw-123456!x"))
        response = self.client.get(reverse("dashboard:edit", args=["settings", 1]))
        self.assertContains(response, 'name="color_footer_bg"')
        self.assertContains(response, 'type="color"')
