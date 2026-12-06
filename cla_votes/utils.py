from datetime import datetime

from django.conf import settings
from django.shortcuts import resolve_url
from django.utils import timezone
from django.utils.html import format_html


def current_school_year():
    now = timezone.now()
    return now.year - 1 if 1 <= now.month < 9 else now.year


def school_year_start():
    return timezone.make_aware(datetime(current_school_year(), 9, 1))


def admin_link(view_name, *args, **kwargs):
    """Read-only input in the admin with the absolute URL of a view, for copy-pasting."""
    url = f"https://{settings.ALLOWED_HOSTS[0]}{resolve_url(view_name, *args, **kwargs)}"
    return format_html("<input class='vTextField' value='{}' readonly>", url)
