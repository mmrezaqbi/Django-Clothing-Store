import io
import tempfile
import zipfile
from decimal import Decimal
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.contrib.auth.models import Group, Permission, User
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse

from blog.models import Article
from orders.models import Order
from payments.models import PaymentGateway
from shop.models import Category, Color, Product, ProductImage, ProductVariant, Size

from . import backup


def make_site():
    parent = Category.objects.create(name="=مردانه", slug="men")
    child = Category.objects.create(name="کت", slug="coat", parent=parent)
    product = Product.objects.create(name="کت\nزمستانی", slug="کت", price=Decimal("1000"))
    product.categories.add(child)
    size, color = Size.objects.create(name="XL-test"), Color.objects.create(name="آبی-test")
    product.sizes.add(size)
    product.colors.add(color)
    ProductVariant.objects.create(product=product, size=size, color=color, stock=4)
    return product


class MediaMixin:
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        override = override_settings(MEDIA_ROOT=folder.name)
        override.enable()
        self.addCleanup(override.disable)


class BackupTests(MediaMixin, TransactionTestCase):
    def test_full_replace_brings_the_site_back_exactly(self):
        boss = User.objects.create_superuser("boss", "b@x.com", "pw-12345678")
        group = Group.objects.create(name="editors")
        group.permissions.add(Permission.objects.get(codename="change_product"))
        product = make_site()
        gateway = PaymentGateway.objects.first() or PaymentGateway.objects.create()
        PaymentGateway.objects.filter(pk=gateway.pk).update(api_key="top-secret")
        created = Product.objects.get().created_at
        data = backup.export("all")
        with zipfile.ZipFile(data) as archive:
            self.assertNotIn(b"top-secret", archive.read("data/payments.paymentgateway.csv"))
        Product.objects.filter(pk=product.pk).update(name="changed")
        Category.objects.create(name="later", slug="later")
        data.seek(0)
        backup.restore(data, "all", replace=True)
        restored = Product.objects.get()
        self.assertEqual((restored.name, restored.created_at), ("کت\nزمستانی", created))
        self.assertEqual(Category.objects.get(slug="men").name, "=مردانه")
        self.assertFalse(Category.objects.filter(slug="later").exists())
        self.assertEqual(restored.variants.get().stock, 4)
        self.assertEqual(PaymentGateway.objects.get(pk=gateway.pk).api_key, "top-secret")
        self.assertEqual(Group.objects.get().permissions.get().codename, "change_product")
        self.assertTrue(User.objects.get(pk=boss.pk).check_password("pw-12345678"))
        Category.objects.create(name="new", slug="new")          # id sequences still work

    def test_products_merge_keeps_other_rows_and_follows_new_ids(self):
        product = make_site()
        data = backup.export("products")
        ProductVariant.objects.update(stock=0)
        product.delete()
        other = Product.objects.create(name="دیگر", slug="other", price=Decimal("5"))
        backup.restore(data, "products")
        self.assertEqual(Product.objects.count(), 2)
        back = Product.objects.get(slug="کت")
        self.assertEqual((back.variants.get().stock, back.categories.get().slug, back.sizes.count()), (4, "coat", 1))
        self.assertTrue(Product.objects.filter(pk=other.pk, name="دیگر").exists())
        data.seek(0)
        backup.restore(data, "products")                        # twice: no doubles
        self.assertEqual((Product.objects.count(), ProductVariant.objects.count()), (2, 1))

    def test_a_bad_file_changes_nothing_and_orders_send_no_sms(self):
        Order.objects.create()
        data = backup.export("all")
        with mock.patch("sms.signals.notify_order") as sms:
            Order.objects.all().delete()
            backup.restore(data, "all")
        sms.assert_not_called()
        self.assertEqual(Order.objects.count(), 1)
        with self.assertRaises(backup.BackupError):
            backup.restore(io.BytesIO(b"nope"), "all")
        data.seek(0)
        with self.assertRaises(backup.BackupError):
            backup.restore(data, "products")

    def test_articles_without_their_author_and_unsafe_files(self):
        author = User.objects.create_user("writer")
        Article.objects.create(title="مقاله", slug="a", author=author)
        data = backup.export("articles")
        Article.objects.all().delete()
        author.delete()
        with zipfile.ZipFile(data, "a") as archive:
            archive.writestr("media/shell.php", "x")
            archive.writestr("media/../escape.png", "x")
        data.seek(0)
        self.assertEqual(backup.restore(data, "articles")["media"], 0)
        self.assertIsNone(Article.objects.get().author)


class BackupMediaTests(MediaMixin, TransactionTestCase):
    def test_files_move_to_a_new_server_and_missing_ones_are_reported(self):
        root = Path(settings.MEDIA_ROOT)
        for name in ("products/gallery/a.jfif", "products/videos/b.m4v", "editor/inside text.png"):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_bytes(b"data")
        product = Product.objects.create(name="p", slug="p", price=Decimal("1"), try_on_video="products/videos/b.m4v",
                                         description='<img src="/media/editor/inside%20text.png">')
        ProductImage.objects.create(product=product, image="products/gallery/a.jfif")
        ProductImage.objects.create(product=product, image="products/gallery/gone.jpg")
        data = backup.export("products")
        with zipfile.ZipFile(data) as archive:
            self.assertEqual(archive.read("missing-files.txt"), b"products/gallery/gone.jpg")
        data.seek(0)
        with tempfile.TemporaryDirectory() as other, override_settings(MEDIA_ROOT=other):
            result = backup.restore(data, "products")
            self.assertEqual((result["media"], result["missing"]), (3, ["products/gallery/gone.jpg"]))
            self.assertTrue((Path(other) / "editor/inside text.png").is_file())


class BackupScreenTests(MediaMixin, TestCase):
    def test_superuser_only_and_download(self):
        url = reverse("dashboard:backup")
        self.client.force_login(User.objects.create_user("staff", password="pw-12345678", is_staff=True))
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(User.objects.create_superuser("boss", "b@x.com", "pw-12345678"))
        self.assertContains(self.client.get(url), 'id="articles"')
        for scope in ("all", "products", "categories", "articles"):
            response = self.client.post(url, {"scope": scope, "action": "export"})
            self.assertEqual(response["Content-Type"], "application/zip")
            zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content))).read("manifest.json")
