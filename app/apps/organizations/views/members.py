from apps.core.placeholders import PlaceholderView
from apps.organizations.permissions import OrganizationMemberMixin, OrganizationOwnerMixin


class MemberListView(OrganizationMemberMixin, PlaceholderView):
    template_name = "organizations/detail/members/members.html"


class MemberAddView(OrganizationOwnerMixin, PlaceholderView):
    pass


class MemberRemoveView(OrganizationOwnerMixin, PlaceholderView):
    pass
