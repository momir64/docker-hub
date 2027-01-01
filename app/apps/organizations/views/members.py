from django.views.generic import TemplateView

from apps.core.placeholders import PlaceholderView
from apps.organizations.permissions import OrganizationMemberMixin, OrganizationOwnerMixin
from apps.organizations.views.organizations import OrganizationPageMixin


class MemberListView(OrganizationMemberMixin, OrganizationPageMixin, TemplateView):
    template_name = "organizations/detail/members/members.html"
    tab = "members"


class MemberAddView(OrganizationOwnerMixin, PlaceholderView):
    pass


class MemberRemoveView(OrganizationOwnerMixin, PlaceholderView):
    pass
