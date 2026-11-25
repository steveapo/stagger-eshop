"""URL routes of the engagement app, served under /engagement/.

URL names are plain (no app_name), e.g. {% url 'rate_product' slug %}, so
every name must be unique across the whole project.
"""

from django.urls import path

from . import views

urlpatterns = [
    path("rate/<slug:slug>/", views.rate_product, name="rate_product"),
    path("wishlist/<slug:slug>/", views.toggle_wishlist, name="toggle_wishlist"),
]
