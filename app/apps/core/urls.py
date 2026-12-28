from django.urls import path

from .views import health, home, style_guide

app_name = "core"

urlpatterns = [
    path("health/", health.health, name="health"),
    path("", home.HomeView.as_view(), name="home"),
    path("ui/", style_guide.StyleGuideView.as_view(), name="style_guide"),
    path("ui/dialog/", style_guide.SampleDialogView.as_view(), name="style_guide_dialog"),
]
