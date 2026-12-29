from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("calls/", views.call_list, name="call-list"),
    path("calls/<uuid:pk>/", views.call_detail, name="call-detail"),
    path("calls/<uuid:pk>/status/", views.call_status, name="call-status"),
    path(
        "webhooks/<slug:provider>/calls/<uuid:pk>/script/<str:token>/",
        views.provider_script,
        name="provider-script",
    ),
    path(
        "webhooks/<slug:provider>/calls/<uuid:pk>/",
        views.provider_callback,
        name="provider-callback",
    ),
]
