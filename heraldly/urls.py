from django.contrib import admin
from django.urls import include, path

from calls.forms import ThrottledAdminAuthenticationForm

admin.site.login_form = ThrottledAdminAuthenticationForm
admin.site.site_header = "Heraldly admin"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("calls.urls")),
]
