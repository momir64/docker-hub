from apps.core.placeholders import PlaceholderView


class RepositoryHomeView(PlaceholderView):
    template_name = "repositories/mine/mine.html"


class RepositoryCreateView(PlaceholderView):
    template_name = "repositories/mine/create/create.html"


class RepositoryDetailView(PlaceholderView):
    template_name = "repositories/detail/detail.html"


class RepositorySettingsView(PlaceholderView):
    template_name = "repositories/detail/settings/settings.html"


class RepositoryDeleteView(PlaceholderView):
    template_name = "repositories/detail/settings/delete/delete.html"
