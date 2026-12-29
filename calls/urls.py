from django.contrib.auth import views as auth_views
from django.urls import path

from . import views
from .forms import ThrottledAuthenticationForm

urlpatterns = [
    path("", views.home, name="home"),
    path("calls/", views.call_list, name="call-list"),
    path("calls/<uuid:pk>/", views.call_detail, name="call-detail"),
    path("calls/<uuid:pk>/status/", views.call_status, name="call-status"),
    path(
        "webhooks/<slug:provider>/calls/<uuid:pk>/",
        views.provider_callback,
        name="provider-callback",
    ),
    path(
        "login/",
        auth_views.LoginView.as_view(
            authentication_form=ThrottledAuthenticationForm, redirect_authenticated_user=True
        ),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
]
