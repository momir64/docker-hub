from apps.accounts.permissions import AdminRequiredMixin
from apps.core.placeholders import PlaceholderView


class OfficialListView(AdminRequiredMixin, PlaceholderView):
    template_name = "repositories/official_list/official_list.html"


class OfficialCreateView(AdminRequiredMixin, PlaceholderView):
    template_name = "repositories/official_list/official_create/official_create.html"
