from django.shortcuts import get_object_or_404
from django.views.generic import ListView

from apps.accounts.models import Role, User
from apps.repositories.access import visible_to


class UserPageView(ListView):
    """Public page of a regular user. The shown account is `owner`, because `user` is the signed-in visitor."""

    template_name = "repositories/user/user.html"
    paginate_by = 12

    def get_queryset(self):
        self.owner = get_object_or_404(User, username=self.kwargs["username"], role=Role.USER)
        repos = visible_to(self.request.user).filter(owner_user=self.owner)
        return repos.select_related("owner_user", "owner_org").with_star_count().order_by("-updated_at", "-pk")

    def get_context_data(self, **kwargs):
        return super().get_context_data(**kwargs) | {
            "owner": self.owner,
            "full_name": f"{self.owner.first_name} {self.owner.last_name}".strip(),
        }
