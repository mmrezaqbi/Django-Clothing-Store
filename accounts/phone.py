"""Iranian mobile numbers: one canonical form (09123456789) for the database, the SMS panel and the login lockout."""
import re

# Persian (۰-۹) and Arabic-Indic (٠-٩) digits -> ASCII digits
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_SEPARATORS = re.compile(r"[\s\-().\u200c\u200f\u200e]")
_MOBILE = re.compile(r"^09\d{9}$")


def to_ascii_digits(value):
    return str(value or "").translate(_DIGITS)


def normalize_phone(raw):
    """
    '۰۹۱۲ ۳۴۵ ۶۷۸۹', '+98 912 345 6789', '0098 912 345 6789' and '9123456789' all give '09123456789'.
    Returns None when the value is not an Iranian mobile number.
    """
    value = _SEPARATORS.sub("", to_ascii_digits(raw))
    if value.startswith("+"):
        value = value[1:]
    if value.startswith("0098") and len(value) == 14:
        value = "0" + value[4:]
    elif value.startswith("98") and len(value) == 12:
        value = "0" + value[2:]
    elif value.startswith("9") and len(value) == 10:
        value = "0" + value
    return value if _MOBILE.match(value) else None
