from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend

from .phone import normalize_phone


def users_for_identifier(identifier):
    """
    The accounts a site login identifier points to: an e-mail address, or an Iranian mobile number.
    Accounts made by SMS registration have the mobile number as username (and no e-mail address).
    """
    User = get_user_model()
    identifier = (identifier or "").strip()
    if "@" in identifier:
        return User._default_manager.filter(email__iexact=identifier)
    phone = normalize_phone(identifier)
    if phone:
        return User._default_manager.filter(username=phone)
    return User._default_manager.none()


class EmailBackend(ModelBackend):
    """
    Authenticates by e-mail address or mobile number: authenticate(request, email=..., password=...).
    Other usernames are never looked at here (the admin panel keeps using Django's ModelBackend).
    """

    def authenticate(self, request, email=None, password=None, **kwargs):
        if not email or password is None:
            return None
        User = get_user_model()
        # Email is not unique in the default User model; take the oldest account if duplicated.
        user = users_for_identifier(email).order_by("pk").first()
        if user is None:
            User().set_password(password)  # same timing as a real check (mitigates user enumeration)
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
