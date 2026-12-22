"""Sidebar menu of the panel, arranged in collapsible categories."""
from django import template
from django.urls import reverse

from .. import panel_i18n

register = template.Library()

panel_i18n.TEXTS.update({
    "فروش": ("Sales", "المبيعات"),
    "مقالات و محتوا": ("Articles & content", "المقالات والمحتوى"),
    "آمار و سئو": ("Analytics & SEO", "الإحصاءات والسيو"),
    "تنظیمات": ("Settings", "الإعدادات"),
    "جست‌وجو در منو": ("Search the menu", "ابحث في القائمة"),
    "موردی در منو پیدا نشد.": ("No menu item matches.", "لا يوجد عنصر مطابق في القائمة."),
})

# (title, icon, registry group titles it contains)
SECTIONS = (
    ("فروشگاه", "bi-shop", ("فروشگاه",)),
    ("فروش", "bi-cart-check", ("سفارش‌ها", "تخفیف و فروش ویژه", "پرداخت")),
    ("مقالات و محتوا", "bi-journal-richtext", ("محتوا",)),
    ("آمار و سئو", "bi-graph-up-arrow", ("سئو",)),
    ("تنظیمات", "bi-gear", ("ظاهر سایت", "پیامک", "کاربران")),
)


@register.simple_tag(takes_context=True)
def panel_menu(context):
    request = context["request"]
    match = request.resolver_match
    name, key = match.url_name, match.kwargs.get("key")
    user, perms = request.user, context["perms"]
    groups = {g["title"]: g["items"] for g in context.get("nav", [])}

    def page(url_name, title, icon, allowed):
        if not allowed:
            return []
        return [{"url": reverse(f"dashboard:{url_name}"), "title": title, "icon": icon, "on": name == url_name}]

    extra = {
        "فروش": page("single_sizes", "تک‌سایزها", "bi-tags", context.get("can_single_sizes")),
        "آمار و سئو": (page("stats", "آمار بازدید", "bi-bar-chart", context.get("can_stats"))
                      + page("seo_report", "گزارش سئو", "bi-google", context.get("can_seo_report"))
                      + page("search_console", "تنظیمات Search Console", "bi-plug", user.is_superuser)),
        "تنظیمات": (page("sms", "ارسال پیامک", "bi-send", perms["sms"]["view_smsmessage"])
                    + page("backup", "پشتیبان‌گیری و بازیابی", "bi-database-down", user.is_superuser)),
    }
    known = {g for _, _, titles in SECTIONS for g in titles}
    others = tuple(g for g in groups if g not in known)   # a new group must never disappear from the menu
    sections = []
    for title, icon, titles in SECTIONS:
        if title == "تنظیمات":
            titles = titles + others
        links = [{"url": reverse("dashboard:list", args=[r.key]), "title": r.title, "icon": r.icon,
                  "on": key == r.key} for g in titles for r in groups.get(g, [])]
        links += extra.get(title, [])
        if links:
            sections.append({"title": title, "icon": icon, "links": links,
                             "open": any(link["on"] for link in links)})
    return sections
