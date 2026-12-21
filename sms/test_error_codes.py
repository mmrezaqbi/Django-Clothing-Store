"""Return codes of the shared service line (pattern) method, see https://www.melipayamak.com/api/sendbybasenumber2/"""
import json
from unittest import mock

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from .client import BASE_NUMBER_ERRORS, MelipayamakClient, SmsError
from .models import SmsTemplate


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return json.dumps(self.payload).encode()


def send(payload):
    client = MelipayamakClient("user", "pass", "3000x", timeout=3)
    with mock.patch("sms.client.urllib.request.urlopen", return_value=FakeResponse(payload)):
        return client.send_by_base_number("123456", "09123456789", 777)


class BaseNumberCodesTests(SimpleTestCase):
    def test_long_tracking_id_is_success(self):
        self.assertEqual(send({"Value": "1234567890123456789", "RetStatus": 1, "StrRetStatus": "Ok"}),
                         "1234567890123456789")

    def test_every_documented_code_is_an_error_with_its_reason(self):
        for code, reason in BASE_NUMBER_ERRORS.items():
            with self.subTest(code=code):
                with self.assertRaises(SmsError) as ctx:
                    send({"Value": str(code), "RetStatus": 1, "StrRetStatus": "Ok"})
                self.assertIn(reason, str(ctx.exception))
                self.assertIn(str(code), str(ctx.exception))

    def test_code_is_an_error_even_when_the_panel_sets_another_status(self):
        with self.assertRaisesMessage(SmsError, "لیست سیاه"):
            send({"Value": "35", "RetStatus": 35, "StrRetStatus": "Blacklist"})

    def test_a_credit_like_number_is_not_taken_for_an_error_code(self):
        # 14 digits can never be a code; the check must look at the whole number, not its start
        self.assertEqual(send({"Value": "10123456789012", "RetStatus": 1}), "10123456789012")


class TemplateLinkTests(SimpleTestCase):
    def test_pattern_templates_refuse_links(self):
        template = SmsTemplate(event="order_shipped", text="سفارش {number}: {tracking_url}", body_id="123")
        with self.assertRaises(ValidationError):
            template.clean()

    def test_plain_templates_may_carry_links(self):
        SmsTemplate(event="order_shipped", text="سفارش {number}: {tracking_url}", body_id="").clean()
