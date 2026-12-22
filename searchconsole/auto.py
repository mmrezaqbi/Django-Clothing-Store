"""
Runs the download inside the web application, so no cron job is needed: once a day, started by the first request
after the last run is old enough (and by the "download now" button). One database update decides which process
runs it, so several workers never run it twice.
"""
import logging
import threading
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db import connections
from django.db.models import Q
from django.utils import timezone

log = logging.getLogger(__name__)

EVERY = timedelta(hours=23)
MANUAL_GAP = timedelta(minutes=10)
INSPECT_PER_RUN = 100


def _job():
    from .client import Client
    from .sync import run
    try:
        run(Client(), inspect=INSPECT_PER_RUN)
    except Exception:                                    # a background job must never die silently
        log.exception("Search Console download failed")
    finally:
        connections.close_all()


def start(gap=MANUAL_GAP):
    """Starts a download unless one was started less than `gap` ago. True when it started."""
    from .models import SearchConsoleSettings
    now = timezone.now()
    SearchConsoleSettings.load()
    claimed = SearchConsoleSettings.objects.filter(
        Q(sync_started_at__isnull=True) | Q(sync_started_at__lt=now - gap), pk=1).update(sync_started_at=now)
    if claimed:
        threading.Thread(target=_job, name="search-console-sync").start()
    return bool(claimed)


def maybe_start():
    from .client import is_configured
    from .models import SearchConsoleSettings
    if not cache.add("gsc:auto-checked", 1, 3600):       # look at most once an hour
        return False
    saved = SearchConsoleSettings.objects.filter(pk=1).first()
    if not saved or not saved.auto_sync or not is_configured():
        return False
    return start(EVERY)


class AutoSyncMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if settings.GSC_AUTO_SYNC:
            try:
                maybe_start()
            except Exception:                            # never break a page because of the report
                log.exception("Search Console auto download could not start")
        return response
