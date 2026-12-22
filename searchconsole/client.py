"""
A small read-only client of the Search Console API, authenticated with a Google service account.
Only the standard library and `cryptography` (already a dependency) are needed. HTTPS_PROXY is honoured.
"""
import base64
import json
import time
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import ProxyHandler, Request, build_opener, urlopen

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from django.conf import settings

SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
TOKEN_URI = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/webmasters/v3"
INSPECT = "https://searchconsole.googleapis.com/v1/urlInspection/index:inspect"
VERIFY = "https://www.googleapis.com/siteVerification/v1"
# only for claim(): verifying ownership and adding the property need more than reading
OWNER_SCOPE = "https://www.googleapis.com/auth/siteverification https://www.googleapis.com/auth/webmasters"
ATTEMPTS = 3              # a connection that drops half way (SSL: UNEXPECTED_EOF) usually works the next time
ROW_LIMIT = 25000
TIMEOUT = 30


class SearchConsoleError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def config():
    """The connection in force: what is saved in the panel wins over the .env values."""
    from .models import SearchConsoleSettings
    saved = SearchConsoleSettings.objects.filter(pk=1).first() or SearchConsoleSettings()
    return {
        "site": saved.site_url or settings.GSC_SITE_URL,
        "credentials": saved.credentials,
        "unreadable": bool(getattr(saved.credentials, "raw", "")),      # stored with another SECRET_KEY
        "file": settings.GSC_CREDENTIALS_FILE,
        "proxy": saved.proxy_url,
    }


def is_configured():
    current = config()
    return bool(current["site"] and (current["credentials"] or current["file"]))


def read_account(text):
    """(email, private key) of a service account JSON. Raises SearchConsoleError without quoting the content."""
    try:
        account = json.loads(text)
        key = serialization.load_pem_private_key(account["private_key"].encode(), password=None)
        return str(account["client_email"]), key
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise SearchConsoleError(f"The service account file cannot be used ({type(exc).__name__}).") from None


def _read(request, proxy):
    opener = build_opener(ProxyHandler({"http": proxy, "https": proxy})).open if proxy else urlopen
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with opener(request, timeout=TIMEOUT) as response:
                return response.read()
        except HTTPError:                                   # Google answered: asking again changes nothing
            raise
        except (URLError, HTTPException, OSError) as exc:
            # a timeout already cost TIMEOUT seconds, so it is not repeated
            if attempt == ATTEMPTS or isinstance(getattr(exc, "reason", exc), TimeoutError):
                raise
            time.sleep(attempt)


def _open(request, proxy=""):
    try:
        return json.loads(_read(request, proxy) or b"{}")
    except HTTPError as exc:
        body = exc.read().decode(errors="replace")
        try:
            error = json.loads(body)["error"]
            detail = error.get("message", body) if isinstance(error, dict) else json.loads(body).get("error_description", error)
        except (ValueError, KeyError, TypeError):
            detail = body
        raise SearchConsoleError(f"HTTP {exc.code}: {str(detail)[:300]}", exc.code) from exc
    except (URLError, HTTPException, OSError, ValueError) as exc:    # no network, timeout, not JSON
        raise SearchConsoleError(f"Google is unreachable: {getattr(exc, 'reason', exc)}") from exc


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=")


class Client:
    def __init__(self, scope=SCOPE):
        self.scope = scope
        current = config()
        self.site, self.proxy = current["site"], current["proxy"]
        text = current["credentials"]
        if not self.site or not (text or current["file"]):
            raise SearchConsoleError("The Search Console connection is not set up (panel: Search Console settings).")
        if not text:
            try:
                with open(current["file"], encoding="utf-8") as handle:
                    text = handle.read()
            except (OSError, ValueError) as exc:
                raise SearchConsoleError(f"The service account file cannot be used ({type(exc).__name__}).") from None
        self.email, self.key = read_account(text)
        self._token, self._expires = "", 0

    def token(self):
        if self._token and time.time() < self._expires - 60:
            return self._token
        now = int(time.time())
        claims = {"iss": self.email, "scope": self.scope, "aud": TOKEN_URI, "iat": now, "exp": now + 3600}
        signing_input = b".".join(_b64(json.dumps(part).encode()) for part in ({"alg": "RS256", "typ": "JWT"}, claims))
        signature = self.key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
        form = urlencode({"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                          "assertion": (signing_input + b"." + _b64(signature)).decode()})
        answer = _open(Request(TOKEN_URI, data=form.encode(),
                               headers={"Content-Type": "application/x-www-form-urlencoded"}), self.proxy)
        self._token, self._expires = answer["access_token"], now + int(answer.get("expires_in", 3600))
        return self._token

    def _call(self, url, body=None, method=None):
        headers = {"Authorization": f"Bearer {self.token()}"}
        data = None
        if body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        return _open(Request(url, data=data, headers=headers, method=method), self.proxy)

    def _property(self):
        return f"{API}/sites/{quote(self.site, safe='')}"

    def search_analytics(self, start, end, dimensions):
        """Every row of the period, page by page."""
        offset = 0
        while True:
            rows = self._call(f"{self._property()}/searchAnalytics/query", {
                "startDate": start.isoformat(), "endDate": end.isoformat(), "dimensions": list(dimensions),
                "rowLimit": ROW_LIMIT, "startRow": offset,
            }).get("rows", [])
            yield from rows
            if len(rows) < ROW_LIMIT:
                return
            offset += ROW_LIMIT

    def sitemaps(self):
        return self._call(f"{self._property()}/sitemaps").get("sitemap", [])

    def inspect(self, url):
        answer = self._call(INSPECT, {"inspectionUrl": url, "siteUrl": self.site})
        return answer.get("inspectionResult", {}).get("indexStatusResult", {})

    # --- ownership, without "Add user" (Search Console may answer "email not found" for new service accounts) ---

    def verification_file(self):
        """The name of the file Google wants to find at the root of the site."""
        answer = self._call(f"{VERIFY}/token",
                            {"site": {"type": "SITE", "identifier": self.site}, "verificationMethod": "FILE"})
        return str(answer.get("token", ""))

    def verify_ownership(self):
        """Google reads the file from the site and records the service account as an owner."""
        self._call(f"{VERIFY}/webResource?verificationMethod=FILE",
                   {"site": {"type": "SITE", "identifier": self.site}})

    def add_property(self):
        """Puts the property in the service account's own Search Console list."""
        self._call(self._property(), method="PUT")
