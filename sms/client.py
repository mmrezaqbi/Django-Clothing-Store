"""
Thin client for the Melipayamak REST web service (the same endpoints as github.com/Melipayamak/melipayamak-python,
`melipayamak.sms.rest.Rest`).

Why not `pip install melipayamak`: the package imports zeep (SOAP) even for REST calls, and its `requests.post` has
no timeout, so one hanging connection could freeze a checkout. This client needs no extra package and always
times out.
"""
import json
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://rest.payamak-panel.com/api/SendSMS/"
DEFAULT_TIMEOUT = 10


class SmsError(Exception):
    """The SMS could not be sent (the message is safe to show to staff; it never contains the credentials)."""


# Codes of the pattern service (shared line), from Melipayamak's documentation.
PATTERN_ERRORS = {
    "-111": "IP درخواست‌کننده نامعتبر است", "-110": "به‌جای رمز عبور باید ApiKey وارد شود",
    "-109": "باید IP سرور را در پنل مجاز کنید", "-108": "IP به‌دلیل تلاش ناموفق مسدود شده است",
    "-10": "در متغیرها لینک وجود دارد", "-5": "تعداد متغیرها با متن پترن همخوانی ندارد",
    "-4": "کد متن (bodyId) صحیح یا تأییدشده نیست", "-1": "دسترسی وب‌سرویس غیرفعال است",
    "0": "نام کاربری یا رمز عبور صحیح نیست", "2": "اعتبار کافی نیست", "7": "متن حاوی کلمهٔ فیلترشده است",
    "10": "کاربر فعال نیست", "12": "مدارک کاربر کامل نیست", "18": "شمارهٔ گیرنده نامعتبر است",
    "19": "از محدودیت ساعتی فراتر رفته‌اید", "35": "شماره در لیست سیاه مخابرات است",
}


class MelipayamakClient:
    def __init__(self, username, password, sender="", timeout=DEFAULT_TIMEOUT):
        self.username = username
        self.password = password
        self.sender = sender
        self.timeout = timeout

    def _post(self, endpoint, data):
        body = urllib.parse.urlencode({"username": self.username, "password": self.password, **data}).encode()
        request = urllib.request.Request(
            BASE_URL + endpoint, data=body, method="POST",
            headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raise SmsError(f"خطای سرور ملی‌پیامک (HTTP {exc.code})") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise SmsError("اتصال به سرور ملی‌پیامک برقرار نشد.") from exc
        try:
            result = json.loads(raw.decode("utf-8-sig"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise SmsError("پاسخ ملی‌پیامک قابل خواندن نبود.") from exc
        if not isinstance(result, dict):
            raise SmsError("پاسخ ملی‌پیامک قابل خواندن نبود.")
        return result

    @staticmethod
    def _value(result):
        """RetStatus 1 = accepted; Value is then the tracking id (or the credit). Anything else is an error."""
        if str(result.get("RetStatus")) != "1":
            detail = result.get("StrRetStatus") or result.get("RetStatus") or "?"
            raise SmsError(f"ملی‌پیامک پیامک را نپذیرفت: {detail}")
        return str(result.get("Value", ""))

    def send(self, to, text):
        """Send from the sender line; returns the tracking id (recId)."""
        return self._value(self._post("SendSMS", {"to": to, "from": self.sender, "text": text, "isFlash": "false"}))

    def send_by_base_number(self, variables, to, body_id):
        """Send an approved template of the shared service line; `variables` are separated by ';'."""
        result = self._post("BaseServiceNumber", {"text": variables, "to": to, "bodyId": body_id})
        value = str(result.get("Value", ""))
        if value in PATTERN_ERRORS:     # a short code instead of a tracking id (recId)
            raise SmsError(f"ملی‌پیامک پیامک را نپذیرفت: {PATTERN_ERRORS[value]} ({value})")
        return self._value(result)

    def get_credit(self):
        return self._value(self._post("GetCredit", {}))
BASE_NUMBER_ERRORS = PATTERN_ERRORS
