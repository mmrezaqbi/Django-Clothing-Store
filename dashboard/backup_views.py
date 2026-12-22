"""Panel screen "backup and restore" (superuser only): the file holds customers, orders and password hashes."""
from django.contrib import messages
from django.contrib.admin.models import CHANGE
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.http import FileResponse
from django.shortcuts import redirect
from django.utils import timezone

from . import audit, backup
from .models import SiteSettings
from .panel_i18n import t
from .views import page, panel_required

PARTS = (
    ("all", "کل اطلاعات سایت", "bi-database"),
    ("products", "محصولات", "bi-bag-heart"),
    ("categories", "دسته‌بندی‌ها", "bi-diagram-3"),
    ("articles", "مقالات", "bi-journal-richtext"),
)


@panel_required
def backup_screen(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    if request.method != "POST":
        return page(request, "dashboard/backup.html", parts=PARTS)

    scope = request.POST.get("scope")
    if scope not in dict((k, v) for k, v, _ in PARTS):
        raise PermissionDenied
    if request.POST.get("action") == "export":
        content = backup.export(scope, with_media=bool(request.POST.get("media")))
        name = f"backup-{scope}-{timezone.localtime():%Y%m%d-%H%M}.zip"
        return FileResponse(content, as_attachment=True, filename=name, content_type="application/zip")

    upload = request.FILES.get("file")
    replace = scope == "all" and bool(request.POST.get("replace"))
    if not upload:
        messages.error(request, t("اول فایل ZIP خروجی را انتخاب کنید."))
    elif not request.POST.get("confirm"):
        messages.error(request, t("برای بازیابی، تأیید را تیک بزنید."))
    else:
        try:
            result = backup.restore(upload, scope, replace=replace)
        except backup.BackupError as exc:
            messages.error(request, f"{t('بازیابی انجام نشد و چیزی تغییر نکرد:')} {t(str(exc))}")
        else:
            if User.objects.filter(pk=request.user.pk).exists():    # a full replace may have removed this admin
                audit.record(request.user, SiteSettings.load(), CHANGE, [f"restore {scope}"])
            messages.success(request, t("بازیابی انجام شد. تعداد ردیف: {rows}، فایل: {files}").format(
                rows=sum(result["rows"].values()), files=result["media"]))
            if result["missing"]:
                messages.warning(request, t("{count} فایل در این سرور پیدا نشد، از جمله: {names}").format(
                    count=len(result["missing"]), names="، ".join(result["missing"][:5])))
    return redirect("dashboard:backup")
