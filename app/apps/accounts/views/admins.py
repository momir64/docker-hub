from apps.core.placeholders import PlaceholderView


class AdminListView(PlaceholderView):
    template_name = "accounts/admin_list/admin_list.html"


class AdminCreateView(PlaceholderView):
    template_name = "accounts/admin_list/admin_create/admin_create.html"
