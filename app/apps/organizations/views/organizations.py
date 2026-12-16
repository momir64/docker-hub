from apps.core.placeholders import PlaceholderView


class OrganizationListView(PlaceholderView):
    template_name = "organizations/list/list.html"


class OrganizationCreateView(PlaceholderView):
    template_name = "organizations/list/create/create.html"


class OrganizationDetailView(PlaceholderView):
    template_name = "organizations/detail/detail.html"


class OrganizationSettingsView(PlaceholderView):
    template_name = "organizations/detail/settings/settings.html"


class OrganizationDeactivateView(PlaceholderView):
    template_name = "organizations/detail/settings/deactivate/deactivate.html"
