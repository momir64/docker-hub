from django.views.generic import TemplateView

from apps.core.placeholders import PlaceholderView
from apps.organizations.permissions import OrganizationMemberMixin, OrganizationOwnerMixin
from apps.organizations.views.organizations import OrganizationPageMixin


class TeamListView(OrganizationMemberMixin, OrganizationPageMixin, TemplateView):
    template_name = "organizations/detail/teams/teams.html"
    tab = "teams"


class TeamCreateView(OrganizationOwnerMixin, OrganizationPageMixin, TemplateView):
    template_name = "organizations/detail/teams/team_create/team_create.html"
    tab = "teams"


class TeamDetailView(OrganizationMemberMixin, OrganizationPageMixin, TemplateView):
    template_name = "organizations/detail/teams/team_detail/team_detail.html"
    tab = "teams"


class TeamEditView(OrganizationOwnerMixin, OrganizationPageMixin, TemplateView):
    template_name = "organizations/detail/teams/team_detail/team_edit/team_edit.html"
    tab = "teams"


class TeamDeleteView(OrganizationOwnerMixin, PlaceholderView):
    template_name = "organizations/detail/teams/team_detail/team_delete/team_delete.html"


class TeamMemberAddView(OrganizationOwnerMixin, PlaceholderView):
    pass


class TeamMemberRemoveView(OrganizationOwnerMixin, PlaceholderView):
    pass


class TeamPermissionSetView(OrganizationOwnerMixin, PlaceholderView):
    pass
