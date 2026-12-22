import json
from unittest import mock

from cryptography.hazmat.primitives import serialization
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase, override_settings

from . import auto
from . import client as gsc
from .models import SearchConsoleSettings
from .tests import KEY, FakeGoogle

URL = "/panel/search-console/"


def key_file(text=None):
    pem = KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption()).decode()
    text = text or json.dumps({"client_email": "bot@x.iam.gserviceaccount.com", "private_key": pem})
    return SimpleUploadedFile("key.json", text.encode(), content_type="application/json")


@override_settings(GSC_SITE_URL="", GSC_CREDENTIALS_FILE="")
class ConnectionScreenTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client.force_login(User.objects.create_superuser("boss", "b@x.com", "pw-12345678"))

    def save(self, **extra):
        data = {"action": "save", "site_url": "https://example.com", "auto_sync": "on", "key_file": key_file()}
        return self.client.post(URL, {**data, **extra})

    def test_saved_encrypted_and_never_shown(self):
        self.assertEqual(self.save().status_code, 302)
        self.assertTrue(gsc.is_configured())
        self.assertEqual(gsc.Client().site, "https://example.com/")
        with connection.cursor() as cursor:
            cursor.execute("SELECT credentials FROM searchconsole_searchconsolesettings")
            self.assertTrue(cursor.fetchone()[0].startswith("enc:v1:"))
        html = self.client.get(URL).content.decode()
        self.assertNotIn("PRIVATE KEY", html)
        self.assertIn("bot@x.iam.gserviceaccount.com", html)

    def test_empty_boxes_keep_the_secrets(self):
        self.save(proxy_url="http://u:p@proxy:8080")
        self.client.post(URL, {"action": "save", "site_url": "sc-domain:example.com"})
        saved = SearchConsoleSettings.load()
        self.assertEqual(saved.proxy_url, "http://u:p@proxy:8080")
        self.assertTrue(saved.credentials)
        self.assertNotIn("u:p@proxy", self.client.get(URL).content.decode())

    def test_wrong_file_is_refused(self):
        response = self.save(key_file=key_file("not json"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(gsc.is_configured())

    def test_connection_button(self):
        self.save()
        with mock.patch.object(gsc, "urlopen", FakeGoogle()):
            response = self.client.post(URL, {"action": "test"}, follow=True)
        self.assertTrue(all(m.level_tag == "success" for m in response.context["messages"]))
        self.assertIn("1", str(list(response.context["messages"])[-1]))

    def test_download_starts_once(self):
        self.save()
        with mock.patch.object(auto.threading, "Thread") as thread:
            self.assertTrue(auto.maybe_start())
            cache.clear()
            self.assertFalse(auto.maybe_start())
        self.assertEqual(thread.call_count, 1)

    def test_staff_cannot_open_it(self):
        self.client.force_login(User.objects.create_user("staff", password="pw-12345678", is_staff=True))
        self.assertEqual(self.client.get(URL).status_code, 403)
