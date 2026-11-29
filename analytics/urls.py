"""URL routes of the analytics app, mounted at /dashboard/admin/.

URL names are plain (no app_name), e.g. {% url 'home' %}, so every name must
be unique across the whole project.
"""

from django.urls import path

from . import views

urlpatterns = [
    path("", views.DashboardView.as_view(), name="analytics_dashboard"),
    path("api/stats/", views.StatsApiView.as_view(), name="analytics_stats"),
]
