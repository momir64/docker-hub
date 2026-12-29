from apps.core.placeholders import PlaceholderView
from apps.organizations.permissions import OrganizationMemberMixin, OrganizationOwnerMixin


class TeamListView(OrganizationMemberMixin, PlaceholderView):
    template_name = "organizations/detail/teams/teams.html"


class TeamCreateView(OrganizationOwnerMixin, PlaceholderView):
    template_name = "organizations/detail/teams/team_create/team_create.html"


class TeamDetailView(OrganizationMemberMixin, PlaceholderView):
    template_name = "organizations/detail/teams/team_detail/team_detail.html"


class TeamEditView(OrganizationOwnerMixin, PlaceholderView):
    template_name = "organizations/detail/teams/team_detail/team_edit/team_edit.html"


class TeamDeleteView(OrganizationOwnerMixin, PlaceholderView):
    template_name = "organizations/detail/teams/team_detail/team_delete/team_delete.html"


class TeamMemberAddView(OrganizationOwnerMixin, PlaceholderView):
    pass


class TeamMemberRemoveView(OrganizationOwnerMixin, PlaceholderView):
    pass


class TeamPermissionSetView(OrganizationOwnerMixin, PlaceholderView):
    pass
