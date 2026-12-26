from apps.accounts.permissions import AdminRequiredMixin
from apps.core.placeholders import PlaceholderView


class OrganizationAdminListView(AdminRequiredMixin, PlaceholderView):
    template_name = "organizations/admin_list/admin_list.html"


class OrganizationBadgesView(AdminRequiredMixin, PlaceholderView):
    pass
