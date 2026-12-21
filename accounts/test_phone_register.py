"""Registration with a mobile number and an SMS code (Persian site), and login with that number."""
from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone, translation

from . import otp, sms_sender as sms
from .models import PhoneVerification, Profile
from .phone import normalize_phone

User = get_user_model()
STRONG = "Xr9!pLq2#vB"
PHONE = "09123456789"


class NormalizePhoneTests(TestCase):
    def test_every_spelling_gives_one_number(self):
        for raw in ("09123456789", "۰۹۱۲۳۴۵۶۷۸۹", "٠٩١٢٣٤٥٦٧٨٩", "9123456789", "+98 912 345 6789",
                    "0098-912-345-6789", "98 912 345 6789", " 0912 345 6789 ", "(0912) 345.6789"):
            self.assertEqual(normalize_phone(raw), PHONE, raw)

    def test_other_values_are_rejected(self):
        for raw in ("", None, "0912345678", "091234567890", "02112345678", "abc", "user@example.com", "+971501234567"):
            self.assertIsNone(normalize_phone(raw), raw)


@override_settings(SMS_BACKEND="locmem")
class PhoneRegisterTests(TestCase):
    def setUp(self):
        sms.outbox.clear()
        translation.activate("fa")
        self.addCleanup(translation.deactivate)
        self.register = reverse("accounts:register")
        self.verify = reverse("accounts:register_verify")
        self.resend = reverse("accounts:register_resend")
        self.complete = reverse("accounts:register_complete")

    # helpers
    def send_code(self, phone=PHONE):
        return self.client.post(self.register, {"phone": phone})

    def code(self):
        return sms.outbox[-1][1]

    def confirm(self, phone=PHONE):
        self.send_code(phone)
        return self.client.post(self.verify, {"code": self.code()})

    def finish(self, **over):
        data = {"full_name": "Ali Rezaei", "password": STRONG, "confirm_password": STRONG, "terms": "on"}
        data.update(over)
        return self.client.post(self.complete, data)

    # step 1
    def test_persian_register_page_asks_for_the_mobile_number(self):
        r = self.client.get(self.register)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'name="phone"')
        self.assertNotContains(r, 'name="email"')

    def test_other_languages_keep_email_registration(self):
        with translation.override("en"):
            url = reverse("accounts:register")
        r = self.client.get(url)
        self.assertContains(r, 'name="email"')
        self.assertNotContains(r, 'name="phone"')

    def test_number_gets_a_code_and_moves_to_step_two(self):
        r = self.send_code("۰۹۱۲ ۳۴۵ ۶۷۸۹")
        self.assertRedirects(r, self.verify, fetch_redirect_response=False)
        self.assertEqual(len(sms.outbox), 1)
        phone, code = sms.outbox[0]
        self.assertEqual(phone, PHONE)
        self.assertRegex(code, r"^\d{6}$")
        verification = PhoneVerification.objects.get()
        self.assertNotIn(code, verification.code_hash)       # only a hash is stored
        self.assertEqual(User.objects.count(), 0)            # no account before the code is confirmed

    def test_invalid_number_is_rejected_and_nothing_is_sent(self):
        r = self.send_code("12345")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.context["form"].errors["phone"])
        self.assertEqual((len(sms.outbox), PhoneVerification.objects.count()), (0, 0))

    def test_registered_number_is_rejected(self):
        User.objects.create_user(PHONE, password=STRONG)
        r = self.send_code()
        self.assertTrue(r.context["form"].errors["phone"])
        self.assertEqual(len(sms.outbox), 0)

    def test_second_code_waits_for_the_cooldown(self):
        self.send_code()
        r = self.send_code()
        self.assertEqual(r.status_code, 200)
        self.assertIn("ثانیه", str(r.context["form"].non_field_errors()))
        self.assertEqual(len(sms.outbox), 1)

    def test_hourly_limit_per_number(self):
        for _ in range(otp.MAX_SENDS_PER_PHONE):
            PhoneVerification.objects.create(phone=PHONE, code_hash="x", expires_at=timezone.now(),
                                             used=True)
        PhoneVerification.objects.update(created_at=timezone.now() - otp.RESEND_COOLDOWN - timedelta(seconds=5))
        r = self.send_code()
        self.assertIn("دقیقه", str(r.context["form"].non_field_errors()))
        self.assertEqual(len(sms.outbox), 0)

    def test_failed_sms_shows_an_error_and_keeps_nothing(self):
        with mock.patch("accounts.sms_sender.send_verification_code", side_effect=sms.SmsError("down")):
            r = self.send_code()
        self.assertEqual(r.status_code, 200)
        self.assertIn("پیامک", str(r.context["form"].non_field_errors()))
        self.assertEqual(PhoneVerification.objects.count(), 0)
        self.assertNotIn("reg_phone", self.client.session)

    # step 2
    def test_verify_page_needs_a_number_first(self):
        self.assertRedirects(self.client.get(self.verify), self.register, fetch_redirect_response=False)

    def test_correct_code_moves_to_step_three(self):
        r = self.confirm()
        self.assertRedirects(r, self.complete, fetch_redirect_response=False)
        self.assertEqual(User.objects.count(), 0)
        self.assertEqual(self.client.get(self.complete).status_code, 200)

    def test_code_may_be_typed_with_persian_digits(self):
        self.send_code()
        persian = self.code().translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
        r = self.client.post(self.verify, {"code": persian})
        self.assertRedirects(r, self.complete, fetch_redirect_response=False)

    def test_wrong_code_counts_tries_then_locks(self):
        self.send_code()
        wrong = "000000" if self.code() != "000000" else "111111"
        for _ in range(otp.MAX_ATTEMPTS - 1):
            r = self.client.post(self.verify, {"code": wrong})
            self.assertTrue(r.context["form"].errors["code"])
        r = self.client.post(self.verify, {"code": wrong})            # the last try: now locked
        self.assertIn("جدید", str(r.context["form"].non_field_errors() or r.context["form"].errors["code"]))
        r = self.client.post(self.verify, {"code": self.code()})      # even the right code no longer works
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("reg_verified", self.client.session)

    def test_expired_code_is_refused(self):
        self.send_code()
        PhoneVerification.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        r = self.client.post(self.verify, {"code": self.code()})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("reg_verified", self.client.session)

    def test_only_the_newest_code_works(self):
        self.send_code()
        old = self.code()
        PhoneVerification.objects.update(created_at=timezone.now() - otp.RESEND_COOLDOWN - timedelta(seconds=5))
        self.client.post(self.resend)
        new = self.code()
        self.assertEqual(len(sms.outbox), 2)
        if old != new:
            r = self.client.post(self.verify, {"code": old})
            self.assertNotIn("reg_verified", self.client.session)
        r = self.client.post(self.verify, {"code": new})
        self.assertRedirects(r, self.complete, fetch_redirect_response=False)

    def test_resend_respects_the_cooldown(self):
        self.send_code()
        r = self.client.post(self.resend, follow=True)
        self.assertEqual(len(sms.outbox), 1)
        self.assertContains(r, "ثانیه")

    # step 3
    def test_complete_page_needs_a_confirmed_number(self):
        self.assertRedirects(self.client.get(self.complete), self.register, fetch_redirect_response=False)
        self.send_code()   # a code was sent but not confirmed
        self.assertRedirects(self.client.get(self.complete), self.register, fetch_redirect_response=False)
        self.assertRedirects(self.finish(), self.register, fetch_redirect_response=False)
        self.assertEqual(User.objects.count(), 0)

    def test_full_flow_creates_the_account_after_the_code(self):
        self.confirm()
        r = self.finish()
        self.assertRedirects(r, reverse("home"), fetch_redirect_response=False)
        user = User.objects.get()
        self.assertEqual((user.username, user.email, user.first_name, user.last_name), (PHONE, "", "Ali", "Rezaei"))
        self.assertTrue(user.check_password(STRONG))
        self.assertEqual(Profile.objects.get(user=user).phone, PHONE)
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)
        self.assertTrue(PhoneVerification.objects.get().used)
        self.assertNotIn("reg_verified", self.client.session)

    def test_confirmation_is_good_for_one_account_only(self):
        self.confirm()
        verified = self.client.session["reg_verified"]
        self.finish()
        self.client.logout()
        session = self.client.session
        session["reg_verified"] = verified          # replaying the old proof
        session.save()
        self.assertRedirects(self.finish(), self.register, fetch_redirect_response=False)
        self.assertEqual(User.objects.count(), 1)

    def test_old_confirmation_expires(self):
        self.confirm()
        PhoneVerification.objects.update(verified_at=timezone.now() - otp.VERIFIED_TTL - timedelta(seconds=1))
        self.assertRedirects(self.finish(), self.register, fetch_redirect_response=False)
        self.assertEqual(User.objects.count(), 0)

    def test_password_rules_and_terms(self):
        self.confirm()
        self.assertIn("confirm_password", self.finish(confirm_password="other123!X").context["form"].errors)
        self.assertIn("password", self.finish(password="12345678", confirm_password="12345678").context["form"].errors)
        self.assertIn("terms", self.finish(terms="").context["form"].errors)
        self.assertEqual(User.objects.count(), 0)

    def test_safe_next_is_followed_external_is_not(self):
        self.client.post(self.register + "?next=/cart/", {"phone": PHONE, "next": "/cart/"})
        self.client.post(self.verify, {"code": self.code()})
        self.assertRedirects(self.finish(), "/cart/", fetch_redirect_response=False)
        self.client.logout()
        self.client.post(self.register, {"phone": "09120000001", "next": "https://evil.com/"})
        self.client.post(self.verify, {"code": self.code()})
        self.assertRedirects(self.finish(), reverse("home"), fetch_redirect_response=False)

    def test_logged_in_visitor_is_sent_away(self):
        self.confirm()
        self.finish()
        for url in (self.register, self.verify, self.complete):
            self.assertEqual(self.client.get(url).status_code, 302)


class PhoneLoginTests(TestCase):
    def setUp(self):
        translation.activate("fa")
        self.addCleanup(translation.deactivate)
        self.user = User.objects.create_user(PHONE, password=STRONG, first_name="Ali")
        self.url = reverse("accounts:login")

    def test_login_page_in_persian_accepts_text(self):
        r = self.client.get(self.url)
        self.assertContains(r, 'name="email"')
        self.assertNotContains(r, 'type="email"')

    def test_login_with_the_mobile_number_in_any_spelling(self):
        for raw in (PHONE, "۰۹۱۲۳۴۵۶۷۸۹", "+98 912 345 6789"):
            self.client.logout()
            r = self.client.post(self.url, {"email": raw, "password": STRONG})
            self.assertRedirects(r, reverse("home"), fetch_redirect_response=False)
            self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk, raw)

    def test_wrong_password_and_unknown_number(self):
        for number, password in ((PHONE, "nope"), ("09120000009", STRONG)):
            r = self.client.post(self.url, {"email": number, "password": password})
            self.assertEqual(r.status_code, 200)
            self.assertNotIn("_auth_user_id", self.client.session)

    def test_spellings_share_one_lockout(self):
        from .lockout import ACCOUNT_LIMIT
        spellings = [PHONE, "۰۹۱۲۳۴۵۶۷۸۹", "+989123456789", "9123456789"]
        for i in range(ACCOUNT_LIMIT + 2):
            self.client.post(self.url, {"email": spellings[i % len(spellings)], "password": "wrong-%d" % i})
        r = self.client.post(self.url, {"email": PHONE, "password": STRONG})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_inactive_account_is_reported(self):
        self.user.is_active = False
        self.user.save()
        r = self.client.post(self.url, {"email": PHONE, "password": STRONG})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_profile_can_be_saved_without_an_email(self):
        from .account_forms import ProfileForm
        form = ProfileForm(self.user, {"first_name": "Ali", "last_name": "R", "email": "", "phone": PHONE})
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.user.refresh_from_db()
        self.assertEqual((self.user.username, self.user.email), (PHONE, ""))
        # a second mobile-only customer must not be told that "" is taken
        other = User.objects.create_user("09120000002", password=STRONG)
        self.assertTrue(ProfileForm(other, {"first_name": "B", "email": "", "phone": ""}).is_valid())


class PanelBackendTests(TestCase):
    """The code goes out through the dashboard's SMS panel settings (sms.models.SmsSettings)."""

    def setUp(self):
        from sms.models import SmsSettings
        self.config = SmsSettings.load()
        self.config.username, self.config.password, self.config.sender = "u", "p", "3000123"
        self.config.verify_body_id = ""
        self.config.save()

    def reply(self, payload=None, error=None):
        target = "sms.client.MelipayamakClient._post"
        if error:
            return mock.patch(target, side_effect=error)
        return mock.patch(target, return_value=payload or {"Value": "1", "RetStatus": 1, "StrRetStatus": "Ok"})

    @override_settings(SMS_BACKEND="panel", SMS_VERIFY_BODY_ID="", SMS_CODE_TEXT="code {code}")
    def test_plain_text_from_the_sender_line_even_when_order_sms_is_off(self):
        self.assertFalse(self.config.enabled)
        with self.reply() as post:
            sms.send_verification_code(PHONE, "123456")
        endpoint, data = post.call_args.args
        self.assertEqual(endpoint, "SendSMS")
        self.assertEqual((data["to"], data["from"], data["text"]), (PHONE, "3000123", "code 123456"))

    @override_settings(SMS_BACKEND="panel", SMS_VERIFY_BODY_ID="1234")
    def test_shared_line_template_gets_the_code_as_its_variable(self):
        with self.reply() as post:
            sms.send_verification_code(PHONE, "123456")
        endpoint, data = post.call_args.args
        self.assertEqual(endpoint, "BaseServiceNumber")
        self.assertEqual((data["text"], data["to"], data["bodyId"]), ("123456", PHONE, 1234))

    @override_settings(SMS_BACKEND="panel", SMS_VERIFY_BODY_ID="")
    def test_refusal_network_error_and_missing_settings_raise(self):
        from sms.client import SmsError as PanelError
        with self.reply({"Value": "0", "RetStatus": 0, "StrRetStatus": "bad"}):
            self.assertRaises(sms.SmsError, sms.send_verification_code, PHONE, "123456")
        with self.reply(error=PanelError("down")):
            self.assertRaises(sms.SmsError, sms.send_verification_code, PHONE, "123456")
        self.config.password = ""
        self.config.save()
        self.assertRaises(sms.SmsError, sms.send_verification_code, PHONE, "123456")

    def test_console_backend_is_refused_in_production(self):
        with override_settings(SMS_BACKEND="console", DEBUG=False):
            self.assertRaises(sms.SmsError, sms.send_verification_code, PHONE, "123456")


@override_settings(SMS_BACKEND="locmem")
class PersianChoiceAndOtpLoginTests(TestCase):
    def setUp(self):
        sms.outbox.clear()
        translation.activate("fa")
        self.addCleanup(translation.deactivate)
        self.register = reverse("accounts:register")
        self.otp = reverse("accounts:login_otp")
        self.verify = reverse("accounts:login_otp_verify")
        self.resend = reverse("accounts:login_otp_resend")
        self.user = User.objects.create_user(PHONE, password=STRONG, first_name="Ali")

    # registration: the visitor chooses
    def test_persian_register_offers_both_ways(self):
        r = self.client.get(self.register)
        self.assertContains(r, 'name="phone"')
        self.assertContains(r, "?method=email")
        r = self.client.get(self.register + "?method=email")
        self.assertContains(r, 'name="email"')
        self.assertNotContains(r, 'name="phone"')
        self.assertContains(r, 'action="%s?method=email"' % self.register)

    def test_persian_email_registration_still_creates_the_account(self):
        r = self.client.post(self.register + "?method=email", {
            "full_name": "Sara Ahmadi", "email": "sara@example.com", "password": STRONG,
            "confirm_password": STRONG, "terms": "on"})
        self.assertEqual(r.status_code, 302, getattr(r, "context", None) and r.context["form"].errors)
        self.assertTrue(User.objects.filter(email="sara@example.com").exists())

    # one-time code login
    def test_login_page_links_to_code_login(self):
        self.assertContains(self.client.get(reverse("accounts:login")), self.otp)

    def code(self):
        return sms.outbox[-1][1]

    def test_login_with_a_sms_code(self):
        r = self.client.post(self.otp, {"phone": "۰۹۱۲۳۴۵۶۷۸۹"})
        self.assertRedirects(r, self.verify, fetch_redirect_response=False)
        self.assertEqual(sms.outbox[-1][0], PHONE)
        self.assertNotIn("_auth_user_id", self.client.session)
        r = self.client.post(self.verify, {"code": self.code()})
        self.assertRedirects(r, reverse("home"), fetch_redirect_response=False)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)
        self.assertTrue(PhoneVerification.objects.get().used)

    def test_unknown_number_gets_no_sms(self):
        r = self.client.post(self.otp, {"phone": "09120000009"})
        self.assertTrue(r.context["form"].errors["phone"])
        self.assertEqual(len(sms.outbox), 0)

    def test_inactive_account_gets_no_sms(self):
        self.user.is_active = False
        self.user.save()
        r = self.client.post(self.otp, {"phone": PHONE})
        self.assertTrue(r.context["form"].errors["phone"])
        self.assertEqual(len(sms.outbox), 0)

    def test_wrong_code_does_not_log_in_and_locks(self):
        self.client.post(self.otp, {"phone": PHONE})
        wrong = "000000" if self.code() != "000000" else "111111"
        for _ in range(otp.MAX_ATTEMPTS):
            self.client.post(self.verify, {"code": wrong})
        self.client.post(self.verify, {"code": self.code()})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_code_is_single_use(self):
        self.client.post(self.otp, {"phone": PHONE})
        code = self.code()
        self.client.post(self.verify, {"code": code})
        self.client.logout()
        session = self.client.session
        session["login_phone"] = PHONE
        session.save()
        self.client.post(self.verify, {"code": code})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_register_code_cannot_log_in(self):
        # a code asked for during registration must not work on the login page (different purpose)
        other = "09120000003"
        self.client.post(self.register, {"phone": other})
        code = self.code()
        session = self.client.session
        session["login_phone"] = PHONE
        session.save()
        self.client.post(self.verify, {"code": code})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_resend_respects_the_cooldown_and_next_is_safe(self):
        self.client.post(self.otp + "?next=https://evil.com/", {"phone": PHONE, "next": "https://evil.com/"})
        self.client.post(self.resend)
        self.assertEqual(len(sms.outbox), 1)
        r = self.client.post(self.verify, {"code": self.code()})
        self.assertRedirects(r, reverse("home"), fetch_redirect_response=False)

    def test_verify_page_needs_a_number_first(self):
        self.assertRedirects(self.client.get(self.verify), self.otp, fetch_redirect_response=False)

    def test_other_languages_have_no_code_login(self):
        with translation.override("en"):
            url = reverse("accounts:login_otp")
        self.assertEqual(self.client.get(url).status_code, 302)
