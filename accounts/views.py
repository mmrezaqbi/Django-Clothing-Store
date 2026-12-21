import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render, resolve_url
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import get_language, gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from . import otp, sms_sender
from .backends import users_for_identifier
from .forms import LoginForm, LoginPhoneForm, PhoneCompleteForm, PhoneForm, RegisterForm, VerifyCodeForm

logger = logging.getLogger(__name__)

BACKEND = "accounts.backends.EmailBackend"


def _next_url(request):
    """Where to go after login/register: a safe ?next= value, or the default page."""
    target = request.POST.get("next") or request.GET.get("next") or ""
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()},
                                                  require_https=request.is_secure()):
        return target
    return resolve_url(settings.LOGIN_REDIRECT_URL)


@sensitive_post_parameters("password")
@csrf_protect
@never_cache
def login_view(request):
    if request.user.is_authenticated:
        return redirect(_next_url(request))

    form = LoginForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.get_user()
        login(request, user, backend=BACKEND)  # fires user_logged_in -> guest cart is merged
        if not form.cleaned_data["remember"]:
            request.session.set_expiry(0)  # end the session when the browser closes
        messages.success(request, _("Welcome, %(name)s.") % {"name": user.first_name or user.email or user.get_username()})
        return redirect(_next_url(request))

    return render(request, "login.html", {"form": form, "phone_auth": _phone_auth(),
                                          "next": request.GET.get("next", request.POST.get("next", ""))})


@sensitive_post_parameters("password", "confirm_password")
@csrf_protect
@never_cache
def register_view(request):
    if request.user.is_authenticated:
        return redirect(_next_url(request))
    if _phone_auth() and request.GET.get("method") != "email":
        return phone_register_view(request)   # the Persian site: mobile number + SMS code, or e-mail (?method=email)

    form = RegisterForm(data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user, backend=BACKEND)
        messages.success(request, _("Your account has been created successfully."))
        return redirect(_next_url(request))

    return render(request, "register.html", {"form": form, "phone_auth": _phone_auth(),
                                             "next": request.GET.get("next", request.POST.get("next", ""))})


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, _("You have been signed out."))
    return redirect(settings.LOGOUT_REDIRECT_URL)


# ---------------------------------------------------------------------------
# Registration with a mobile number (Persian site): number -> SMS code -> name and password -> account
# The state between the steps lives in the session, so only the browser that confirmed the code can finish.
# ---------------------------------------------------------------------------

SESSION_PHONE = "reg_phone"        # the number a code was sent to
SESSION_VERIFIED = "reg_verified"  # {"phone": ..., "id": PhoneVerification pk} after a correct code
SESSION_NEXT = "reg_next"          # where to go after registering
SESSION_KEYS = (SESSION_PHONE, SESSION_VERIFIED, SESSION_NEXT)

CODE_ERRORS = {
    otp.EXPIRED: "کد منقضی شده یا وجود ندارد. کد جدید دریافت کنید.",
    otp.LOCKED: "تعداد تلاش‌های ناموفق زیاد بود. کد جدید دریافت کنید.",
}


def _is_persian():
    return (get_language() or "").split("-")[0] == "fa"


def _phone_auth():
    """True when this language offers registration / sign-in with a mobile number and an SMS code."""
    return (get_language() or "").split("-")[0] in settings.PHONE_AUTH_LANGUAGES


def _throttle_message(exc):
    if exc.cooldown:
        return f"کد همین چند لحظه پیش ارسال شده است. {exc.seconds} ثانیه دیگر می‌توانید کد جدید بگیرید."
    minutes = max(1, -(-exc.seconds // 60))
    return f"تعداد درخواست کد زیاد بود. حدود {minutes} دقیقه دیگر دوباره تلاش کنید."


def _send_code(request, phone, purpose=otp.REGISTER):
    """Sends a code; returns an error message, or None when it was sent."""
    try:
        otp.issue_code(request, phone, purpose)
    except otp.Throttled as exc:
        return _throttle_message(exc)
    except sms_sender.SmsError:
        logger.exception("Could not send the verification SMS to %s", phone)
        return "ارسال پیامک با مشکل روبه‌رو شد. چند دقیقه دیگر دوباره تلاش کنید."
    return None


def _clear_registration(request):
    for key in SESSION_KEYS:
        request.session.pop(key, None)


def _phone_context(request, step, form, **extra):
    phone = request.session.get(SESSION_PHONE, "")
    return {"step": step, "form": form, "phone": phone, "code_length": otp.CODE_LENGTH,
            "next": request.GET.get("next", request.POST.get("next", "")), **extra}


def phone_register_view(request):
    """Step 1 (called by register_view, which already has the decorators): a correct number gets a code."""
    form = PhoneForm(data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        phone = form.cleaned_data["phone"]
        error = _send_code(request, phone)
        if error is None:
            _clear_registration(request)
            request.session[SESSION_PHONE] = phone
            request.session[SESSION_NEXT] = _next_url(request)
            return redirect("accounts:register_verify")
        form.add_error(None, error)
    return render(request, "register_phone.html", _phone_context(request, "phone", form))


@csrf_protect
@never_cache
def register_verify(request):
    """Step 2: the code from the SMS. A correct code moves on to step 3."""
    if request.user.is_authenticated:
        return redirect(_next_url(request))
    phone = request.session.get(SESSION_PHONE)
    if not phone:
        return redirect("accounts:register")

    form = VerifyCodeForm(data=request.POST or None, code_length=otp.CODE_LENGTH)
    if request.method == "POST" and form.is_valid():
        status, verification, left = otp.check_code(phone, form.cleaned_data["code"])
        if status == otp.OK:
            request.session[SESSION_VERIFIED] = {"phone": phone, "id": verification.pk}
            messages.success(request, "شماره موبایل شما تایید شد.")
            return redirect("accounts:register_complete")
        if status == otp.INVALID:
            form.add_error("code", f"کد درست نیست. {left} بار دیگر می‌توانید تلاش کنید.")
        else:
            form.add_error(None, CODE_ERRORS[status])
    return render(request, "register_phone.html",
                  _phone_context(request, "verify", form, resend_wait=otp.seconds_until_resend(phone)))


@require_POST
@csrf_protect
@never_cache
def register_resend(request):
    """Sends a new code to the number of step 2 (the per-number waiting time applies)."""
    phone = request.session.get(SESSION_PHONE)
    if not phone or request.user.is_authenticated:
        return redirect("accounts:register")
    error = _send_code(request, phone)
    if error is None:
        messages.success(request, "کد جدید برای شما پیامک شد.")
    else:
        messages.error(request, error)
    return redirect("accounts:register_verify")


@sensitive_post_parameters("password", "confirm_password")
@csrf_protect
@never_cache
def register_complete(request):
    """Step 3: name and password. The account is created here, and only after the code was confirmed."""
    if request.user.is_authenticated:
        return redirect(_next_url(request))
    proof = request.session.get(SESSION_VERIFIED) or {}
    phone = proof.get("phone")
    verification = otp.verified_verification(phone, proof.get("id")) if phone else None
    if verification is None:
        if phone:
            messages.error(request, "تایید شماره منقضی شده است. دوباره شماره خود را تایید کنید.")
        _clear_registration(request)
        return redirect("accounts:register")

    form = PhoneCompleteForm(data=request.POST or None, phone=phone)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                user = form.save()
        except IntegrityError:   # someone finished registering this number a moment ago
            _clear_registration(request)
            messages.error(request, "با این شماره قبلاً ثبت‌نام شده است. لطفاً وارد شوید.")
            return redirect("accounts:login")
        verification.used = True
        verification.save(update_fields=["used"])
        target = request.session.get(SESSION_NEXT) or resolve_url(settings.LOGIN_REDIRECT_URL)
        _clear_registration(request)
        login(request, user, backend=BACKEND)
        messages.success(request, _("Your account has been created successfully."))
        if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()},
                                               require_https=request.is_secure()):
            target = resolve_url(settings.LOGIN_REDIRECT_URL)
        return redirect(target)
    return render(request, "register_phone.html", _phone_context(request, "complete", form))


# ---------------------------------------------------------------------------
# One-time SMS code login (Persian site). Only for accounts whose username is their confirmed mobile number.
# ---------------------------------------------------------------------------

SESSION_LOGIN_PHONE = "login_phone"
SESSION_LOGIN_NEXT = "login_next"


def _otp_context(request, step, form, **extra):
    return {"step": step, "form": form, "phone": request.session.get(SESSION_LOGIN_PHONE, ""),
            "code_length": otp.CODE_LENGTH, "next": request.GET.get("next", request.POST.get("next", "")), **extra}


@csrf_protect
@never_cache
def login_otp_view(request):
    """Step 1: the mobile number. If an account has it, a code is sent."""
    if request.user.is_authenticated:
        return redirect(_next_url(request))
    if not _phone_auth():
        return redirect("accounts:login")

    form = LoginPhoneForm(data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        phone = form.cleaned_data["phone"]
        error = _send_code(request, phone, otp.LOGIN)
        if error is None:
            request.session.pop(SESSION_LOGIN_PHONE, None)
            request.session[SESSION_LOGIN_PHONE] = phone
            request.session[SESSION_LOGIN_NEXT] = _next_url(request)
            return redirect("accounts:login_otp_verify")
        form.add_error(None, error)
    return render(request, "login_otp.html", _otp_context(request, "phone", form))


@csrf_protect
@never_cache
def login_otp_verify(request):
    """Step 2: the code from the SMS; a correct code signs the customer in."""
    if request.user.is_authenticated:
        return redirect(_next_url(request))
    phone = request.session.get(SESSION_LOGIN_PHONE)
    if not phone:
        return redirect("accounts:login_otp")

    form = VerifyCodeForm(data=request.POST or None, code_length=otp.CODE_LENGTH)
    if request.method == "POST" and form.is_valid():
        status, verification, left = otp.check_code(phone, form.cleaned_data["code"], otp.LOGIN)
        if status == otp.OK:
            verification.used = True
            verification.save(update_fields=["used"])
            user = users_for_identifier(phone).order_by("pk").first()
            if user is None or not user.is_active:
                form.add_error(None, "حساب کاربری با این شماره پیدا نشد یا غیرفعال است.")
            else:
                target = request.session.get(SESSION_LOGIN_NEXT) or resolve_url(settings.LOGIN_REDIRECT_URL)
                request.session.pop(SESSION_LOGIN_PHONE, None)
                request.session.pop(SESSION_LOGIN_NEXT, None)
                login(request, user, backend=BACKEND)   # fires user_logged_in -> guest cart is merged
                messages.success(request, _("Welcome, %(name)s.") % {"name": user.first_name or user.get_username()})
                if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()},
                                                       require_https=request.is_secure()):
                    target = resolve_url(settings.LOGIN_REDIRECT_URL)
                return redirect(target)
        elif status == otp.INVALID:
            form.add_error("code", f"کد درست نیست. {left} بار دیگر می‌توانید تلاش کنید.")
        else:
            form.add_error(None, CODE_ERRORS[status])
    return render(request, "login_otp.html",
                  _otp_context(request, "verify", form, resend_wait=otp.seconds_until_resend(phone)))


@require_POST
@csrf_protect
@never_cache
def login_otp_resend(request):
    phone = request.session.get(SESSION_LOGIN_PHONE)
    if not phone or request.user.is_authenticated:
        return redirect("accounts:login_otp")
    error = _send_code(request, phone, otp.LOGIN)
    if error is None:
        messages.success(request, "کد جدید برای شما پیامک شد.")
    else:
        messages.error(request, error)
    return redirect("accounts:login_otp_verify")
