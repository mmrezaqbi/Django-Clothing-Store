"""Theme colors editable in the panel (site settings > colors). An empty value keeps the template's own color."""
import re

HEX = re.compile(r"#[0-9a-fA-F]{6}")

# field suffix -> [(CSS selector, property)]. Add a color: a line here, a field on SiteSettings, a migration.
RULES = {
    "color_background": [(':root', '--background-color')],
    "color_section": [('.light-background', '--background-color')],
    "color_surface": [(':root, .light-background', '--surface-color')],
    "color_text": [(':root', '--default-color')],
    "color_heading": [(':root', '--heading-color')],
    "color_button_text": [(':root', '--contrast-color')],
    "color_topbar_bg": [('.header .top-bar', 'background-color')],
    "color_topbar_text": [('.header .top-bar .top-bar-item, .header .top-bar .top-bar-item > a, .header .top-bar .announcement-slider', 'color')],
    "color_header_bg": [('.header', 'background-color')],
    "color_header_text": [('.header .main-header .logo h1, .header .main-header .logo .sitename, .header .main-header .header-actions .header-action-btn', 'color')],
    "color_nav_bg": [('.header .header-nav', 'background-color')],
    "color_nav_text": [(':root', '--nav-color')],
    "color_nav_hover": [(':root', '--nav-hover-color')],
    "color_dropdown_bg": [(':root', '--nav-dropdown-background-color'), (':root', '--nav-mobile-background-color')],
    "color_dropdown_text": [(':root', '--nav-dropdown-color')],
    "color_dropdown_hover": [(':root', '--nav-dropdown-hover-color')],
    "color_footer_bg": [('.footer.dark-background', '--background-color')],
    "color_footer_text": [('.footer.dark-background', '--default-color')],
    "color_footer_heading": [('.footer.dark-background', '--heading-color')],
    "color_footer_accent": [('.footer.dark-background', '--accent-color')],
    "color_footer_accent_text": [('.footer.dark-background', '--contrast-color')],
    "color_mobilebar_bg": [('.bk-mobile-bar', 'background')],
    "color_mobilebar_text": [('.bk-mobile-bar .bk-item:not(.active)', 'color')],
}
FIELDS = ("accent_color",) + tuple(RULES)


def theme_css(site):
    """CSS overrides for the filled colors. Only strict #rrggbb values reach the <style> tag."""
    def value(name):
        v = (getattr(site, name, "") or "").strip()
        return v if HEX.fullmatch(v) else ""

    css = []
    if value("accent_color"):
        css.append(":root{--accent-color:%s}" % value("accent_color"))
    for name, rules in RULES.items():
        if value(name):
            css += ["%s{%s:%s}" % (selector, prop, value(name)) for selector, prop in rules]
    return "".join(css)
