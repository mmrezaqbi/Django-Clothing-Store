"""
A local copy of what Google Search Console reports, filled by `manage.py sync_search_console`.
The panel only ever reads these tables, so it stays fast and keeps working when Google cannot be reached.
Dates are Search Console's own (Pacific time).
"""
from django.db import models

from payments.fields import EncryptedCharField


class Metrics(models.Model):
    date = models.DateField(db_index=True)
    clicks = models.PositiveIntegerField(default=0)
    impressions = models.PositiveIntegerField(default=0)
    position = models.FloatField(default=0)                  # average position of that day

    class Meta:
        abstract = True


class DailyTotal(Metrics):
    """The whole property. (Adding up the page rows would count one search result page several times.)"""


class PageDaily(Metrics):
    page = models.TextField()                                # full address, as Google writes it


class QueryDaily(Metrics):
    query = models.TextField()


class IndexStatus(models.Model):
    """The last URL Inspection answer for one address of the sitemap."""
    url = models.TextField(unique=True)
    verdict = models.CharField(max_length=30, blank=True)    # PASS = on Google; FAIL = error; NEUTRAL = left out
    coverage = models.CharField(max_length=250, blank=True)
    robots_state = models.CharField(max_length=40, blank=True)
    indexing_state = models.CharField(max_length=40, blank=True)
    fetch_state = models.CharField(max_length=40, blank=True)
    google_canonical = models.TextField(blank=True)
    user_canonical = models.TextField(blank=True)
    last_crawl = models.DateTimeField(null=True, blank=True)
    checked_at = models.DateTimeField()

    class Meta:
        verbose_name_plural = "index statuses"

    @property
    def canonical_mismatch(self):
        return bool(self.google_canonical and self.user_canonical and self.google_canonical != self.user_canonical)


class SitemapStatus(models.Model):
    path = models.TextField(unique=True)
    last_submitted = models.DateTimeField(null=True, blank=True)
    last_downloaded = models.DateTimeField(null=True, blank=True)
    is_pending = models.BooleanField(default=False)
    errors = models.PositiveIntegerField(default=0)
    warnings = models.PositiveIntegerField(default=0)
    urls = models.PositiveIntegerField(default=0)
    checked_at = models.DateTimeField()


class SyncRun(models.Model):
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    ok = models.BooleanField(default=False)
    message = models.TextField(blank=True)

    class Meta:
        ordering = ["-started_at", "-pk"]


class SearchConsoleSettings(models.Model):
    """Single row (pk=1): the connection, set in the panel. Empty values fall back to the .env ones."""
    site_url = models.CharField(max_length=300, blank=True)
    credentials = EncryptedCharField(max_length=20000, blank=True)     # the service account JSON (secret)
    client_email = models.CharField(max_length=254, blank=True)        # shown in the panel
    proxy_url = EncryptedCharField(max_length=500, blank=True)         # may hold a password
    auto_sync = models.BooleanField(default=True)
    sync_started_at = models.DateTimeField(null=True, blank=True)
    verification_file = models.CharField(max_length=100, blank=True)   # served at /<name>

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def __str__(self):
        return "Search Console"

    @classmethod
    def load(cls):
        return cls.objects.get_or_create(pk=1)[0]
