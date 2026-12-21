from django import forms
from django.utils.html import format_html


class ColorInput(forms.TextInput):
    """Hex text box plus the browser's color picker; an empty box means "template default"."""

    def render(self, name, value, attrs=None, renderer=None):
        text = super().render(name, value, {**(attrs or {}), "dir": "ltr", "maxlength": 7, "placeholder": "#000000"},
                              renderer)
        return format_html(
            '<span class="color-field" style="display:flex;gap:8px;align-items:center">'
            '<input type="color" value="{}" aria-label="color picker" style="width:48px;height:40px;flex:none"'
            ' oninput="var t=this.nextElementSibling;t.value=this.value;t.dispatchEvent(new Event(\'input\',{{bubbles:true}}))">'
            '{}</span>', value or "#ffffff", text)
