from apps.accounts.permissions import AdminRequiredMixin
from apps.core.placeholders import PlaceholderView


class UserSearchView(AdminRequiredMixin, PlaceholderView):
    template_name = "accounts/user_search/user_search.html"


class UserBadgesView(AdminRequiredMixin, PlaceholderView):
    pass
