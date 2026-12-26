from django.urls import path

from apps.accounts.permissions import admin_required

from .views import official, repositories, stars, tags

app_name = "repositories"

urlpatterns = [
    path("repositories/", repositories.RepositoryHomeView.as_view(), name="mine"),
    path("repositories/new/", repositories.RepositoryCreateView.as_view(), name="create"),

    path("repositories/official/", official.OfficialListView.as_view(), name="official_list"),
    path("repositories/official/new/", official.OfficialCreateView.as_view(), name="official_create"),

    path("r/<str:owner>/<str:name>/", repositories.RepositoryDetailView.as_view(), name="detail"),

    path("r/<str:owner>/<str:name>/tags/", tags.RepositoryTagsView.as_view(), name="tags"),
    path("r/<str:owner>/<str:name>/tags/<str:tag>/delete/", tags.TagDeleteView.as_view(), name="tag_delete"),

    path("r/<str:owner>/<str:name>/settings/", repositories.RepositorySettingsView.as_view(), name="settings"),

    path("r/<str:owner>/<str:name>/delete/", repositories.RepositoryDeleteView.as_view(), name="delete"),

    path("r/<str:owner>/<str:name>/star/", stars.RepositoryStarView.as_view(), name="star"),

    path("_/<str:name>/", repositories.RepositoryDetailView.as_view(), name="official_detail"),
    path("_/<str:name>/tags/", tags.RepositoryTagsView.as_view(), name="official_tags"),
    path(
        "_/<str:name>/tags/<str:tag>/delete/",
        admin_required(tags.TagDeleteView.as_view()),
        name="official_tag_delete",
    ),
    path(
        "_/<str:name>/settings/",
        admin_required(repositories.RepositorySettingsView.as_view()),
        name="official_settings",
    ),
    path("_/<str:name>/delete/", admin_required(repositories.RepositoryDeleteView.as_view()), name="official_delete"),
    path("_/<str:name>/star/", stars.RepositoryStarView.as_view(), name="official_star"),
]
