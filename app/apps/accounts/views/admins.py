from apps.accounts.permissions import SuperAdminRequiredMixin
from apps.core.placeholders import PlaceholderView


class AdminListView(SuperAdminRequiredMixin, PlaceholderView):
    template_name = "accounts/admin_list/admin_list.html"


class AdminCreateView(SuperAdminRequiredMixin, PlaceholderView):
    template_name = "accounts/admin_list/admin_create/admin_create.html"
