"""URL routes of the backoffice app, all served under /manage/.

URL names are plain (no app_name), e.g. {% url 'manage_home' %}, so every
name must be unique across the whole project.

Objects are addressed by primary key, not by slug: a slug can be edited on
these very pages, a key never changes.
"""

from django.urls import path

from backoffice import views

urlpatterns = [
    path("", views.ManageHomeView.as_view(), name="manage_home"),
    # Products
    path("products/", views.ProductListView.as_view(), name="manage_product_list"),
    path(
        "products/new/",
        views.ProductCreateView.as_view(),
        name="manage_product_create",
    ),
    path(
        "products/<int:pk>/edit/",
        views.ProductUpdateView.as_view(),
        name="manage_product_update",
    ),
    path(
        "products/<int:pk>/delete/",
        views.ProductDeleteView.as_view(),
        name="manage_product_delete",
    ),
    # Categories
    path(
        "categories/", views.CategoryListView.as_view(), name="manage_category_list"
    ),
    path(
        "categories/new/",
        views.CategoryCreateView.as_view(),
        name="manage_category_create",
    ),
    path(
        "categories/<int:pk>/edit/",
        views.CategoryUpdateView.as_view(),
        name="manage_category_update",
    ),
    path(
        "categories/<int:pk>/delete/",
        views.CategoryDeleteView.as_view(),
        name="manage_category_delete",
    ),
    # Brands
    path("brands/", views.BrandListView.as_view(), name="manage_brand_list"),
    path("brands/new/", views.BrandCreateView.as_view(), name="manage_brand_create"),
    path(
        "brands/<int:pk>/edit/",
        views.BrandUpdateView.as_view(),
        name="manage_brand_update",
    ),
    path(
        "brands/<int:pk>/delete/",
        views.BrandDeleteView.as_view(),
        name="manage_brand_delete",
    ),
    # Users (administrators only)
    path("users/", views.UserListView.as_view(), name="manage_user_list"),
    path("users/new/", views.UserCreateView.as_view(), name="manage_user_create"),
    path(
        "users/<int:pk>/edit/",
        views.UserUpdateView.as_view(),
        name="manage_user_update",
    ),
    path(
        "users/<int:pk>/delete/",
        views.UserDeleteView.as_view(),
        name="manage_user_delete",
    ),
    # Reviews (privileged users and administrators)
    path("reviews/", views.ReviewListView.as_view(), name="manage_review_list"),
    path(
        "reviews/<int:pk>/delete/",
        views.ReviewDeleteView.as_view(),
        name="manage_review_delete",
    ),
]
