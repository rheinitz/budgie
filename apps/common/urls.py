from django.urls import path

from apps.common.views import AboutView, HomeView, health, set_theme

app_name = "common"

urlpatterns = [
    path("", HomeView.as_view(), name="home"),
    path("about/", AboutView.as_view(), name="about"),
    path("theme/<str:theme>/", set_theme, name="theme"),
    path("health/", health, name="health"),
]
