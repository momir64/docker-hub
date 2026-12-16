from django.urls import path

from .views import search

app_name = "explore"

urlpatterns = [
    path("", search.SearchView.as_view(), name="search"),
]
