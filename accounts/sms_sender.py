"""
Sends the verification code by SMS.

The credentials are the ones of the SMS panel in the dashboard (sms.models.SmsSettings: username, password, sender
line), so there is one place to configure Melipayamak. Only the "enabled" switch (order messages) is not required:
a login code must still go out when order messages are switched off.

SMS_BACKEND (settings / .env):
  panel    the Melipayamak panel configured in the dashboard (default when DEBUG is off)
  console  writes the code to the server log; development only (refused when DEBUG is off); default while DEBUG is on
  locmem   keeps messages in `outbox`; used by the tests

SMS_VERIFY_BODY_ID (optional): id of an approved template of the shared service line whose only variable is the code.
Without it the code is sent as plain text (SMS_CODE_TEXT) from the sender line of the panel settings.
"""
import logging

from django.conf import settings

logger = logging.getLogger(__name__)

outbox = []   # locmem backend: [(phone, code), ...]


class SmsError(Exception):
    """The code could not be handed to the SMS panel."""


def send_verification_code(phone, code):
    backend = getattr(settings, "SMS_BACKEND", "panel")
    if backend == "locmem":
        outbox.append((phone, code))
    elif backend == "console":
        if not settings.DEBUG:
            raise SmsError("SMS_BACKEND=console is only allowed while DEBUG is on.")
        logger.warning("SMS verification code for %s: %s", phone, code)
    elif backend == "panel":
        _send_via_panel(phone, code)
    else:
        raise SmsError(f"Unknown SMS_BACKEND {backend!r}.")


def _send_via_panel(phone, code):
    from sms.client import SmsError as PanelError
    from sms.models import SmsSettings

    config = SmsSettings.load()
    if not config.is_configured:
        raise SmsError("The SMS panel is not configured (username and password in the dashboard).")
    body_id = str(getattr(settings, "SMS_VERIFY_BODY_ID", "") or "").strip()
    body_id = config.verify_body_id.strip() or body_id     # the panel wins over .env
    try:
        client = config.client()   # always times out (10 s)
        if body_id:
            client.send_by_base_number(code, phone, int(body_id))
        elif not config.sender.strip():
            raise SmsError("Neither a verification bodyId nor a sender line is set in the dashboard.")
        else:
            client.send(phone, settings.SMS_CODE_TEXT.format(code=code))
    except (PanelError, ValueError) as exc:
        raise SmsError(f"Melipayamak: {exc}") from exc
