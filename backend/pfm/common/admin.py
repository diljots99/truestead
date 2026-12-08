"""Development admin: lists every model (see `pfm/common/dev_admin.py`)."""

from django.conf import settings
from django.contrib import admin

from pfm.common.dev_admin import register_all

if settings.ENABLE_DJANGO_ADMIN:  # pragma: no branch - the tests run with the admin on
    register_all(admin.site)
