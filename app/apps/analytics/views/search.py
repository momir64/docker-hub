from apps.accounts.permissions import AdminRequiredMixin
from apps.core.placeholders import PlaceholderView


class SearchView(AdminRequiredMixin, PlaceholderView):
    template_name = "analytics/search/search.html"
