"""URL routes of the catalog app.

URL names are plain (no app_name), e.g. {% url 'product_list' %}, so every
name must be unique across the whole project.
"""

from django.urls import path

from . import views

urlpatterns = [
    path("", views.HomeView.as_view(), name="home"),
    path("products/", views.ProductListView.as_view(), name="product_list"),
    # The same view, limited to one category (and its sub-categories).
    path("category/<slug:slug>/", views.ProductListView.as_view(), name="category"),
    path("products/<slug:slug>/", views.ProductDetailView.as_view(), name="product_detail"),
]
