from django import template
from django.urls import reverse
from django.utils.html import format_html

register = template.Library()


@register.simple_tag
def icon(name, size="md", filled=False):
    """Material Symbols icon. Sizes: sm, md, lg, xl."""
    style = " icon-filled" if filled else ""
    return format_html(
        '<span class="material-symbols-outlined icon icon-{}{}" aria-hidden="true" translate="no">{}</span>',
        size,
        style,
        name,
    )


@register.simple_tag(takes_context=True)
def nav_link(context, url_name, icon_name, label, note=""):
    """Sidebar link, highlighted on its own page and on every page below it."""
    url = reverse(url_name)
    path = context["request"].path if "request" in context else ""
    active = path.startswith(url)
    current = format_html(' aria-current="{}"', "page" if path == url else "true") if active else ""
    small = format_html("<small>{}</small>", note) if note else ""
    return format_html(
        '<a class="c-sidebar-link" href="{}"{}>{}<span>{}{}</span></a>',
        url,
        current,
        icon(icon_name, filled=active),
        label,
        small,
    )
