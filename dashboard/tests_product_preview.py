from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from shop.models import Product


class ProductPreviewTests(TestCase):
    def setUp(self):
        self.product = Product.objects.create(name="کت", slug="کت-زمستانی", price=Decimal("1000"), is_active=False)
        with translation.override("fa"):
            self.url = self.product.get_absolute_url()
        self.boss = User.objects.create_superuser("boss", "b@x.com", "pw-12345678")

    def test_only_the_team_previews_an_inactive_product(self):
        self.assertEqual(self.client.get(self.url + "?preview=1").status_code, 404)
        self.client.force_login(User.objects.create_user("staff", password="pw-12345678", is_staff=True))
        self.assertEqual(self.client.get(self.url + "?preview=1").status_code, 404)
        self.client.force_login(self.boss)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        response = self.client.get(self.url + "?preview=1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["X-Frame-Options"], "SAMEORIGIN")
        self.assertContains(response, "noindex")

    def test_the_public_page_still_refuses_frames(self):
        Product.objects.filter(pk=self.product.pk).update(is_active=True)
        self.assertEqual(self.client.get(self.url + "?preview=1")["X-Frame-Options"], "DENY")

    def test_list_and_edit_screens(self):
        self.client.force_login(self.boss)
        listing = self.client.get(reverse("dashboard:list", args=["products"]))
        self.assertContains(listing, "bi-eye")
        self.assertContains(listing, "?preview=1")
        edit = self.client.get(reverse("dashboard:edit", args=["products", self.product.pk]))
        self.assertContains(edit, 'id="pvFrame"')
        self.assertNotContains(self.client.get(reverse("dashboard:new", args=["products"])), 'id="pvFrame"')
