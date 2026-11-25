"""Root URL table: sends each request to the app that owns that part of the site.

Every app keeps its own routes in <app>/urls.py; this file only says under
which prefix each app lives. The recommender has no pages, so no entry here.
"""

from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView

from stagger.spike import upload_check

urlpatterns = [
    # Temporary home page so the site serves something at "/".
    # The catalog app replaces it with the real home view; delete this line then.
    path("", TemplateView.as_view(template_name="catalog/home.html"), name="home"),
    # TEMPORARY upload check for the deploy spike (404 unless switched on).
    # Delete this line together with stagger/spike.py.
    path("spike/upload/", upload_check, name="spike_upload"),
    # Shop pages. Three apps share the "" prefix; Django tries them in order.
    path("", include("catalog.urls")),
    path("", include("accounts.urls")),
    path("", include("orders.urls")),
    # In-site admin pages for staff (the brief requires our own, not Django's).
    path("manage/", include("backoffice.urls")),
    path("engagement/", include("engagement.urls")),
    path("dashboard/admin/", include("analytics.urls")),
    # Django's built-in admin, kept as an extra tool.
    path("admin/", admin.site.urls),
]
