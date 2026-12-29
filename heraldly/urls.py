from django.urls import include, path

urlpatterns = [path("", include("calls.urls"))]
