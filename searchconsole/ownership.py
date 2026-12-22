"""
Makes the service account an owner of the property by itself, for when Search Console refuses to add its e-mail.
Google gives a file name, the shop serves that file, Google reads it. No one else's ownership is touched.
"""
import re

from django.http import Http404, HttpResponse

from .client import OWNER_SCOPE, Client, SearchConsoleError
from .models import SearchConsoleSettings

FILE_NAME = re.compile(r"google[0-9a-z]+\.html")


def claim():
    client = Client(scope=OWNER_SCOPE)
    if not client.site.startswith(("http://", "https://")):
        raise SearchConsoleError("This works only with an address like https://example.com/ (not sc-domain:).")
    name = client.verification_file()
    if not FILE_NAME.fullmatch(name):
        raise SearchConsoleError("Google sent an unexpected verification file name.")
    saved = SearchConsoleSettings.load()
    saved.verification_file = name          # stays: Google checks it again from time to time
    saved.save(update_fields=["verification_file"])
    try:
        client.verify_ownership()
        client.add_property()
    except SearchConsoleError as exc:
        raise SearchConsoleError(f"{exc} [{client.site}{name}]", exc.status) from exc


def verification_page(request, name):
    if not SearchConsoleSettings.objects.filter(pk=1, verification_file=name).exists():
        raise Http404
    return HttpResponse(f"google-site-verification: {name}", content_type="text/html; charset=utf-8")
