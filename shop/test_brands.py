import json
import re

from django.contrib.auth import get_user_model
from django.db.models import ProtectedError
from django.test import TestCase, override_settings

from dashboard.seo_analyzer import analyze
from redirects.models import Redirect
from shop.models import Brand, Product


@override_settings(SHOP_CACHE_SECONDS=0, SITE_URL="https://example.com")
class BrandTests(TestCase):
    def setUp(self):
        self.brand = Brand.objects.create(name="Nike", seo_title="Nike sportswear", meta_description="Buy Nike",
                                          focus_keyword="nike set")
        self.other = Brand.objects.create(name="Puma")
        self.product = Product.objects.create(name="Set one", price=100, brand=self.brand)
        Product.objects.create(name="Set two", price=100, brand=self.other)

    def test_filter_and_live_counts(self):
        response = self.client.get("/fa/shop/?brand=nike")
        self.assertEqual(response.context["total"], 1)
        self.assertEqual(response.context["counts"]["brand"], {"nike": 1, "puma": 1})
        self.assertEqual(self.client.get("/fa/shop/?brand=nike&brand=puma").context["total"], 2)

    def test_landing_page_seo(self):
        html = self.client.get("/fa/shop/?brand=nike").content.decode()
        self.assertIn('<link rel="canonical" href="https://example.com/fa/shop/?brand=nike">', html)
        self.assertIn("Nike sportswear", html)
        self.assertIn("nike set", html)
        self.assertIn('"@type": "Brand"', html)

    def test_noindex_and_combined_filters(self):
        self.assertEqual(self.client.get("/fa/shop/?brand=nike&brand=puma").context["seo"]["indexable"], False)
        self.brand.noindex = True
        self.brand.save()
        self.assertEqual(self.client.get("/fa/shop/?brand=nike").context["seo"]["indexable"], False)
        self.assertNotIn("brand=nike", self.client.get("/sitemap.xml").content.decode())

    def test_sitemap(self):
        self.assertIn("/fa/shop/?brand=nike", self.client.get("/sitemap.xml").content.decode())

    def test_inactive_brand_is_hidden(self):
        self.brand.is_active = False
        self.brand.save()
        response = self.client.get("/fa/shop/")
        self.assertEqual([o["value"] for o in response.context["brand_options"]], ["puma"])
        self.assertEqual(self.product.spec_value("brand"), "")

    def test_product_structured_data(self):
        html = self.client.get(self.product.get_absolute_url()).content.decode()
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        data = next(d for d in map(json.loads, blocks) if d.get("@type") == "Product")
        self.assertEqual(data["brand"]["name"], "Nike")

    def test_slug_change_redirects(self):
        self.brand.slug = "nike-original"
        self.brand.save()
        self.assertTrue(Redirect.objects.filter(old_path="/shop/?brand=nike",
                                                new_path="/shop/?brand=nike-original").exists())
        response = self.client.get("/fa/shop/?brand=nike")
        self.assertEqual(response.status_code, 301)
        self.assertIn("brand=nike-original", response["Location"])

    def test_brand_with_products_cannot_be_deleted(self):
        with self.assertRaises(ProtectedError):
            self.brand.delete()

    def test_panel_and_admin_screens(self):
        self.client.force_login(get_user_model().objects.create_superuser("boss", "b@x.com", "pw-12345678"))
        for url in ("/panel/r/brands/", "/panel/r/brands/new/", f"/panel/r/brands/{self.brand.pk}/",
                    "/panel/r/products/", "/panel/r/products/?f_brand=%s" % self.brand.pk,
                    f"/panel/r/products/{self.product.pk}/", "/admin/shop/brand/", "/admin/shop/brand/add/"):
            response = self.client.get(url, follow=True)
            self.assertEqual(response.status_code, 200, url)

    def test_seo_analyzer(self):
        report = analyze("brands", self.brand, {"name": "Nike", "focus_keyword": "nike"}, "Shop")
        self.assertEqual([r["code"] for r in report], ["fa", "ar", "en"])
