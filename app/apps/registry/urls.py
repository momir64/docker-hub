from django.urls import path

from .views import events, token

app_name = "registry"

urlpatterns = [
    path("token/", token.TokenView.as_view(), name="token"),

    path("events/", events.EventsView.as_view(), name="events"),
]
