"""Panel screen of the connection (superuser only): save it, test it, download now."""
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

from dashboard import audit
from dashboard.panel_i18n import t
from dashboard.views import page, panel_required

from . import auto
from .client import Client, SearchConsoleError, config, is_configured
from .forms import ConnectionForm
from .models import SearchConsoleSettings, SyncRun


@panel_required
def connection(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    saved = SearchConsoleSettings.load()
    action = request.POST.get("action") if request.method == "POST" else None
    form = ConnectionForm(initial={"site_url": saved.site_url, "auto_sync": saved.auto_sync})

    if action == "save":
        form = ConnectionForm(request.POST, request.FILES)
        if form.is_valid():
            data = form.cleaned_data
            saved.site_url, saved.auto_sync = data["site_url"], data["auto_sync"]
            if data["clear_key"]:
                saved.credentials, saved.client_email = "", ""
            if data["key_file"]:
                saved.credentials, saved.client_email = data["key_file"]
            if data["clear_proxy"]:
                saved.proxy_url = ""
            if data["proxy_url"]:                                # an empty box keeps the stored value
                saved.proxy_url = data["proxy_url"]
            saved.sync_started_at = None
            saved.save()
            audit.record(request.user, saved, audit.CHANGE, form.changed_data)     # names only, never values
            messages.success(request, t("ذخیره شد."))
            return redirect("dashboard:search_console")
    elif action == "test":
        try:
            found = Client().sitemaps()
            messages.success(request, t("اتصال برقرار است. تعداد نقشهٔ سایت ثبت‌شده: {n}").format(n=len(found)))
        except SearchConsoleError as exc:
            messages.error(request, f"{t('اتصال برقرار نشد:')} {exc}")
        return redirect("dashboard:search_console")
    elif action == "sync":
        if not is_configured():
            messages.error(request, t("اتصال به Search Console هنوز تنظیم نشده است."))
        elif auto.start():
            messages.success(request, t("دریافت داده شروع شد؛ چند دقیقه بعد «گزارش سئو» را باز کنید."))
        else:
            messages.info(request, t("دریافت به‌تازگی شروع شده است؛ چند دقیقه صبر کنید."))
        return redirect("dashboard:search_console")

    return page(request, "searchconsole/settings.html", form=form, saved=saved, current=config(),
                configured=is_configured(), last_sync=SyncRun.objects.filter(finished_at__isnull=False).first())
