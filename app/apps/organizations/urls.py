from django.urls import path

from .views import badges, members, organizations, teams

app_name = "organizations"

urlpatterns = [
    path("", organizations.OrganizationListView.as_view(), name="list"),
    path("new/", organizations.OrganizationCreateView.as_view(), name="create"),

    path("admin/", badges.OrganizationAdminListView.as_view(), name="admin_list"),

    path("<str:name>/", organizations.OrganizationDetailView.as_view(), name="detail"),
    path("<str:name>/settings/", organizations.OrganizationSettingsView.as_view(), name="settings"),

    path("<str:name>/deactivate/", organizations.OrganizationDeactivateView.as_view(), name="deactivate"),

    path("<str:name>/badges/", badges.OrganizationBadgesView.as_view(), name="badges"),

    path("<str:name>/members/", members.MemberListView.as_view(), name="members"),
    path("<str:name>/members/add/", members.MemberAddView.as_view(), name="member_add"),
    path("<str:name>/members/<str:username>/remove/", members.MemberRemoveView.as_view(), name="member_remove"),

    path("<str:name>/teams/", teams.TeamListView.as_view(), name="teams"),
    path("<str:name>/teams/new/", teams.TeamCreateView.as_view(), name="team_create"),
    path("<str:name>/teams/<int:team_id>/", teams.TeamDetailView.as_view(), name="team_detail"),
    path("<str:name>/teams/<int:team_id>/edit/", teams.TeamEditView.as_view(), name="team_edit"),
    path("<str:name>/teams/<int:team_id>/delete/", teams.TeamDeleteView.as_view(), name="team_delete"),

    path(
        "<str:name>/teams/<int:team_id>/members/add/",
        teams.TeamMemberAddView.as_view(),
        name="team_member_add",
    ),
    path(
        "<str:name>/teams/<int:team_id>/members/<str:username>/remove/",
        teams.TeamMemberRemoveView.as_view(),
        name="team_member_remove",
    ),

    path(
        "<str:name>/teams/<int:team_id>/permissions/",
        teams.TeamPermissionSetView.as_view(),
        name="team_permission_set",
    ),
]
