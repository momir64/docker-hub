from apps.core.placeholders import PlaceholderView


class TeamListView(PlaceholderView):
    template_name = "organizations/detail/teams/teams.html"


class TeamCreateView(PlaceholderView):
    template_name = "organizations/detail/teams/team_create/team_create.html"


class TeamDetailView(PlaceholderView):
    template_name = "organizations/detail/teams/team_detail/team_detail.html"


class TeamEditView(PlaceholderView):
    template_name = "organizations/detail/teams/team_detail/team_edit/team_edit.html"


class TeamDeleteView(PlaceholderView):
    template_name = "organizations/detail/teams/team_detail/team_delete/team_delete.html"


class TeamMemberAddView(PlaceholderView):
    pass


class TeamMemberRemoveView(PlaceholderView):
    pass


class TeamPermissionSetView(PlaceholderView):
    pass
