from django import forms
from django.contrib.auth import authenticate, get_user_model, password_validation
from django.core.validators import validate_email
from django.utils.translation import gettext_lazy as _

from .backends import users_for_identifier
from .models import Profile
from .phone import normalize_phone, to_ascii_digits
from .throttle import seconds_locked, wait_message_minutes

User = get_user_model()


class LoginForm(forms.Form):
    # The field keeps its name, but accepts an e-mail address or a mobile number (accounts made by SMS registration).
    email = forms.CharField(label=_("Email"), max_length=254)
    password = forms.CharField(label=_("Password"), strip=False, widget=forms.PasswordInput)
    remember = forms.BooleanField(label=_("Remember me"), required=False)

    error_messages = {
        "invalid_login": _("Incorrect email or password."),
        "inactive": _("This account is inactive."),
        "locked": _("Too many failed attempts. Please try again in %(minutes)s minutes."),
    }

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean_email(self):
        value = self.cleaned_data["email"].strip()
        if "@" in value:
            try:
                validate_email(value)
            except forms.ValidationError:
                raise forms.ValidationError(_("Enter a valid email address."), code="invalid")
            return value
        phone = normalize_phone(value)   # one spelling per number: the lockout counts attempts per identifier
        if phone is None:
            raise forms.ValidationError(_("Enter a valid email address."), code="invalid")
        return phone

    def clean(self):
        cleaned = super().clean()
        email, password = cleaned.get("email"), cleaned.get("password")
        if email and password:
            # Checked first: while locked, nothing may reveal whether the password was right.
            wait = seconds_locked(self.request, email) if self.request is not None else 0
            if wait:
                raise forms.ValidationError(self.error_messages["locked"], code="locked",
                                            params={"minutes": wait_message_minutes(wait)})
            self.user_cache = authenticate(self.request, email=email, password=password)
            if self.user_cache is None:
                inactive = users_for_identifier(email).filter(is_active=False).first()
                if inactive is not None and inactive.check_password(password):
                    raise forms.ValidationError(self.error_messages["inactive"], code="inactive")
                raise forms.ValidationError(self.error_messages["invalid_login"], code="invalid_login")
        return cleaned

    def get_user(self):
        return self.user_cache


class RegisterForm(forms.Form):
    full_name = forms.CharField(label=_("Full Name"), max_length=150)
    email = forms.EmailField(label=_("Email"), max_length=150)
    password = forms.CharField(label=_("Password"), strip=False, widget=forms.PasswordInput)
    confirm_password = forms.CharField(label=_("Confirm Password"), strip=False, widget=forms.PasswordInput)
    terms = forms.BooleanField(
        label=_("Terms"), error_messages={"required": _("You must accept the terms to create an account.")},
    )

    def clean_full_name(self):
        name = " ".join(self.cleaned_data["full_name"].split())
        if not name:
            raise forms.ValidationError(_("Please enter your name."))
        return name

    def clean_email(self):
        email = User._default_manager.normalize_email(self.cleaned_data["email"]).lower()
        if User._default_manager.filter(email__iexact=email).exists() or \
                User._default_manager.filter(**{f"{User.USERNAME_FIELD}__iexact": email}).exists():
            raise forms.ValidationError(_("An account with this email already exists. Please sign in."))
        return email

    def clean(self):
        cleaned = super().clean()
        password, confirm = cleaned.get("password"), cleaned.get("confirm_password")
        if password and confirm and password != confirm:
            self.add_error("confirm_password", _("The password and its confirmation do not match."))
        elif password:
            first, _sep, last = cleaned.get("full_name", "").partition(" ")
            probe = User(username=cleaned.get("email", ""), email=cleaned.get("email", ""),
                         first_name=first, last_name=last)
            try:
                password_validation.validate_password(password, probe)
            except forms.ValidationError as exc:
                self.add_error("password", exc)
        return cleaned

    def save(self):
        first, _sep, last = self.cleaned_data["full_name"].partition(" ")
        email = self.cleaned_data["email"]
        return User.objects.create_user(
            username=email,  # email doubles as the username (max 150 chars, unique)
            email=email,
            password=self.cleaned_data["password"],
            first_name=first[:150],
            last_name=last[:150],
        )


# --- Registration with a mobile number and an SMS code (Persian site; see accounts/views.py) ----------------------

class PhoneForm(forms.Form):
    """Step 1: the mobile number the code is sent to."""
    phone = forms.CharField(label="شماره موبایل", max_length=30)

    def clean_phone(self):
        phone = normalize_phone(self.cleaned_data["phone"])
        if phone is None:
            raise forms.ValidationError("شماره موبایل معتبر نیست. آن را مثل 09123456789 وارد کنید.")
        if User._default_manager.filter(username=phone).exists():
            raise forms.ValidationError("با این شماره قبلاً ثبت‌نام شده است. لطفاً وارد شوید.")
        return phone


class VerifyCodeForm(forms.Form):
    """Step 2: the code from the SMS."""
    code = forms.CharField(label="کد تایید", max_length=12)

    def __init__(self, *args, code_length=6, **kwargs):
        self.code_length = code_length
        super().__init__(*args, **kwargs)

    def clean_code(self):
        code = "".join(to_ascii_digits(self.cleaned_data["code"]).split())
        if not (code.isascii() and code.isdigit() and len(code) == self.code_length):
            raise forms.ValidationError(f"کد تایید {self.code_length} رقم است.")
        return code


class PhoneCompleteForm(forms.Form):
    """Step 3, after the code was confirmed: name and password. Saving creates the account."""
    full_name = forms.CharField(label="نام و نام خانوادگی", max_length=150)
    password = forms.CharField(label="رمز عبور", strip=False, widget=forms.PasswordInput)
    confirm_password = forms.CharField(label="تکرار رمز عبور", strip=False, widget=forms.PasswordInput)
    terms = forms.BooleanField(label="قوانین", error_messages={"required": "برای ساخت حساب باید قوانین را بپذیرید."})

    def __init__(self, *args, phone, **kwargs):
        self.phone = phone
        super().__init__(*args, **kwargs)

    def clean_full_name(self):
        name = " ".join(self.cleaned_data["full_name"].split())
        if not name:
            raise forms.ValidationError("لطفاً نام خود را وارد کنید.")
        return name

    def clean(self):
        cleaned = super().clean()
        password, confirm = cleaned.get("password"), cleaned.get("confirm_password")
        if password and confirm and password != confirm:
            self.add_error("confirm_password", "رمز عبور و تکرار آن یکسان نیستند.")
        elif password:
            first, _sep, last = cleaned.get("full_name", "").partition(" ")
            probe = User(username=self.phone, first_name=first, last_name=last)
            try:
                password_validation.validate_password(password, probe)
            except forms.ValidationError as exc:
                self.add_error("password", exc)
        return cleaned

    def save(self):
        first, _sep, last = self.cleaned_data["full_name"].partition(" ")
        user = User.objects.create_user(
            username=self.phone,   # the mobile number is the username; there is no e-mail address
            password=self.cleaned_data["password"],
            first_name=first[:150],
            last_name=last[:150],
        )
        profile = Profile.for_user(user)
        profile.phone = self.phone
        profile.save(update_fields=["phone", "updated_at"])
        return user


class LoginPhoneForm(forms.Form):
    """One-time code login, step 1: the mobile number of an existing account."""
    phone = forms.CharField(label="شماره موبایل", max_length=30)

    def clean_phone(self):
        phone = normalize_phone(self.cleaned_data["phone"])
        if phone is None:
            raise forms.ValidationError("شماره موبایل معتبر نیست. آن را مثل 09123456789 وارد کنید.")
        user = User._default_manager.filter(username=phone).first()
        if user is None:
            raise forms.ValidationError("حسابی با این شماره پیدا نشد. ابتدا ثبت‌نام کنید.")
        if not user.is_active:
            raise forms.ValidationError("این حساب غیرفعال است.")
        return phone
