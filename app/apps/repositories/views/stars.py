from django.contrib import messages
from django.shortcuts import redirect
from django.views import View

from apps.accounts.permissions import RegularUserRequiredMixin
from apps.repositories.services import toggle_star
from apps.repositories.views.repositories import RepositoryAccessMixin


class RepositoryStarView(RegularUserRequiredMixin, RepositoryAccessMixin, View):
    def get(self, request, *args, **kwargs):
        """The login page sends a visitor who tried to star back here with GET, which changes nothing."""
        return redirect(self.repo)

    def post(self, request, *args, **kwargs):
        starred = toggle_star(request.user, self.repo)
        messages.success(request, f"Repository {self.repo} has been {'starred' if starred else 'unstarred'}.")
        return redirect(self.repo)
