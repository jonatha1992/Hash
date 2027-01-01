from django.urls import path
from django.contrib.auth.views import LogoutView
from .auth import RateLimitedLoginView

app_name = "rest_framework"

urlpatterns = [
    path("login/", RateLimitedLoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
]
