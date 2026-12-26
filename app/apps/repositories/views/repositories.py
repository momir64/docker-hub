from apps.accounts.permissions import RegularUserPageMixin, RegularUserRequiredMixin
from apps.core.placeholders import PlaceholderView


class RepositoryHomeView(RegularUserPageMixin, PlaceholderView):
    template_name = "repositories/mine/mine.html"
    admin_page = "repositories:official_list"


class RepositoryCreateView(RegularUserRequiredMixin, PlaceholderView):
    template_name = "repositories/mine/create/create.html"


class RepositoryDetailView(PlaceholderView):
    template_name = "repositories/detail/detail.html"


class RepositorySettingsView(PlaceholderView):
    template_name = "repositories/detail/settings/settings.html"


class RepositoryDeleteView(PlaceholderView):
    template_name = "repositories/detail/settings/delete/delete.html"
