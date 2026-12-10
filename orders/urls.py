"""URL routes of the orders app: cart, checkout and order history.

URL names are plain (no app_name), e.g. {% url 'cart' %}, so every name must
be unique across the whole project.
"""

from django.urls import path

from . import views

urlpatterns = [
    path("cart/", views.CartView.as_view(), name="cart"),
    # The two routes that change the cart accept POST only.
    path("cart/add/<slug:slug>/", views.CartAddView.as_view(), name="cart_add"),
    path("cart/update/<slug:slug>/", views.CartUpdateView.as_view(), name="cart_update"),
    path("checkout/", views.CheckoutView.as_view(), name="checkout"),
    path("orders/", views.OrderListView.as_view(), name="order_list"),
    path("orders/<int:pk>/", views.OrderDetailView.as_view(), name="order_detail"),
    path("orders/<int:pk>/edit/", views.OrderEditView.as_view(), name="order_edit"),
    path("orders/<int:pk>/cancel/", views.OrderCancelView.as_view(), name="order_cancel"),
    path(
        "orders/<int:pk>/confirmation/",
        views.OrderConfirmationView.as_view(),
        name="order_confirmation",
    ),
]
