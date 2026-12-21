"""
SMS verification codes for registration.

issue_code()  creates a code and sends it, refusing when the number or the visitor's address asks too often.
check_code()  compares what the visitor typed with the newest code; every try is counted before it is compared,
              so parallel requests cannot get more guesses than MAX_ATTEMPTS.
"""
import hashlib
import hmac
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from . import sms_sender
from .models import PhoneVerification
from .throttle import client_ip

CODE_LENGTH = 6
CODE_TTL = timedelta(minutes=5)             # how long a code can be typed in
VERIFIED_TTL = timedelta(minutes=15)        # how long after a correct code the account may still be completed
RESEND_COOLDOWN = timedelta(seconds=120)    # between two SMS to the same number
SEND_WINDOW = timedelta(hours=1)
MAX_SENDS_PER_PHONE = 5                     # per SEND_WINDOW
MAX_SENDS_PER_IP = 20                       # per SEND_WINDOW
MAX_ATTEMPTS = 5                            # wrong tries per code
KEEP_ROWS = timedelta(days=2)

OK, INVALID, EXPIRED, LOCKED = "ok", "invalid", "expired", "locked"
REGISTER, LOGIN = "register", "login"


class Throttled(Exception):
    """Too many codes asked for. `seconds` is how long to wait; `cooldown` is True for the short per-number wait."""

    def __init__(self, seconds, cooldown):
        super().__init__(seconds)
        self.seconds = max(1, int(seconds))
        self.cooldown = cooldown


def _hash(phone, code):
    return hmac.new(settings.SECRET_KEY.encode(), f"{phone}:{code}".encode(), hashlib.sha256).hexdigest()


def _wait(oldest, now):
    return (oldest + SEND_WINDOW - now).total_seconds()


def seconds_until_resend(phone):
    """Seconds left of the cooldown of this number (0 = a new code may be asked for)."""
    last = PhoneVerification.objects.filter(phone=phone).order_by("-created_at").values_list("created_at", flat=True).first()
    if last is None:
        return 0
    return max(0, int((last + RESEND_COOLDOWN - timezone.now()).total_seconds()) + 1)


def issue_code(request, phone, purpose=REGISTER):
    """Sends a new code to `phone`. Raises Throttled or sms_sender.SmsError (nothing is kept then)."""
    now, ip = timezone.now(), client_ip(request)

    recent = PhoneVerification.objects.filter(phone=phone, created_at__gt=now - SEND_WINDOW)
    last = recent.order_by("-created_at").values_list("created_at", flat=True).first()
    if last is not None and now - last < RESEND_COOLDOWN:
        raise Throttled((last + RESEND_COOLDOWN - now).total_seconds() + 1, cooldown=True)
    if recent.count() >= MAX_SENDS_PER_PHONE:
        oldest = recent.order_by("created_at").values_list("created_at", flat=True).first()
        raise Throttled(_wait(oldest, now), cooldown=False)
    if ip is not None:
        by_ip = PhoneVerification.objects.filter(ip=ip, created_at__gt=now - SEND_WINDOW)
        if by_ip.count() >= MAX_SENDS_PER_IP:
            oldest = by_ip.order_by("created_at").values_list("created_at", flat=True).first()
            raise Throttled(_wait(oldest, now), cooldown=False)

    code = f"{secrets.randbelow(10 ** CODE_LENGTH):0{CODE_LENGTH}d}"
    with transaction.atomic():
        PhoneVerification.objects.filter(phone=phone, purpose=purpose, used=False).update(used=True)  # only the newest code works
        verification = PhoneVerification.objects.create(
            phone=phone, purpose=purpose, code_hash=_hash(phone, code), ip=ip, expires_at=now + CODE_TTL,
        )
        sms_sender.send_verification_code(phone, code)   # SmsError leaves the block: the rows above are rolled back

    if verification.pk % 25 == 0:
        PhoneVerification.objects.filter(created_at__lt=now - KEEP_ROWS).delete()
    return verification


def check_code(phone, code, purpose=REGISTER):
    """Returns (status, verification, tries_left); status is OK, INVALID, EXPIRED or LOCKED."""
    now = timezone.now()
    verification = PhoneVerification.objects.filter(phone=phone, purpose=purpose, used=False).order_by("-created_at").first()
    if verification is None or verification.verified_at is not None or verification.expires_at <= now:
        return EXPIRED, verification, 0
    if verification.attempts >= MAX_ATTEMPTS:
        return LOCKED, verification, 0

    # Count the try first, then compare: two parallel requests both see each other's count.
    PhoneVerification.objects.filter(pk=verification.pk).update(attempts=F("attempts") + 1)
    verification.refresh_from_db()
    if verification.attempts > MAX_ATTEMPTS:
        return LOCKED, verification, 0

    if hmac.compare_digest(_hash(phone, code), verification.code_hash):
        verification.verified_at = now
        verification.save(update_fields=["verified_at"])
        return OK, verification, MAX_ATTEMPTS - verification.attempts
    left = MAX_ATTEMPTS - verification.attempts
    return (INVALID if left > 0 else LOCKED), verification, left


def verified_verification(phone, pk):
    """The verification that proves `phone` was confirmed, if it is still fresh and unused; else None."""
    return PhoneVerification.objects.filter(
        pk=pk, phone=phone, purpose=REGISTER, used=False, verified_at__isnull=False,
        verified_at__gt=timezone.now() - VERIFIED_TTL,
    ).first()
