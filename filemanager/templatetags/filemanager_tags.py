"""Inclusion tags to embed the file manager widget into existing templates."""

from django import template

from ..views import build_client_config

register = template.Library()


@register.inclusion_tag("filemanager/includes/widget.html", takes_context=True)
def render_filemanager(context, root_label=None):
    """Render the embeddable file manager widget for the current request."""
    request = context["request"]
    cfg = build_client_config(request)
    if root_label:
        cfg["rootLabel"] = root_label
    return {
        "request": request,
        "fb_config": cfg,
    }
