from apps.accounts.permissions import RegularUserPageMixin, RegularUserRequiredMixin
from apps.core.placeholders import PlaceholderView


class OrganizationListView(RegularUserPageMixin, PlaceholderView):
    template_name = "organizations/list/list.html"
    admin_page = "organizations:admin_list"


class OrganizationCreateView(RegularUserRequiredMixin, PlaceholderView):
    template_name = "organizations/list/create/create.html"


class OrganizationDetailView(PlaceholderView):
    template_name = "organizations/detail/detail.html"


class OrganizationSettingsView(PlaceholderView):
    template_name = "organizations/detail/settings/settings.html"


class OrganizationDeactivateView(PlaceholderView):
    template_name = "organizations/detail/settings/deactivate/deactivate.html"
