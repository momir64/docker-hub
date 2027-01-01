from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views import View
from django.views.generic import ListView

from apps.accounts.badges import set_badge
from apps.accounts.forms.users import BadgeForm, UserSearchForm
from apps.accounts.models import Role, User
from apps.accounts.permissions import AdminRequiredMixin
from apps.core.badges import Badge


class UserSearchView(AdminRequiredMixin, ListView):
    template_name = "accounts/user_search/user_search.html"
    context_object_name = "users"
    paginate_by = 20

    def get_queryset(self):
        self.filter_form = UserSearchForm(self.request.GET)
        self.query = self.filter_form.cleaned_data["q"] if self.filter_form.is_valid() else ""
        users = User.objects.filter(role=Role.USER).order_by("username")
        if self.query:
            users = users.filter(Q(username__icontains=self.query) | Q(email__icontains=self.query))
        return users

    def get_context_data(self, **kwargs):
        return super().get_context_data(**kwargs) | {
            "filter_form": self.filter_form,
            "is_filtered": bool(self.query),
        }


class BadgeSwitchView(AdminRequiredMixin, View):
    """Switches one badge and returns to the same page and search of the list. A subclass says whose badge it is."""

    list_page = None

    def get_target(self):
        raise NotImplementedError

    def back_to_list(self):
        query_string = self.request.GET.urlencode()
        return redirect(reverse(self.list_page) + (f"?{query_string}" if query_string else ""))

    def get(self, request, *args, **kwargs):
        # The login page returns here with GET when the session expired before the admin clicked a switch.
        self.get_target()
        return self.back_to_list()

    def post(self, request, *args, **kwargs):
        target = self.get_target()
        form = BadgeForm(request.POST)
        if not form.is_valid():
            messages.error(request, "This badge cannot be switched.")
            return self.back_to_list()
        badge, enabled = Badge(form.cleaned_data["badge"]), form.cleaned_data["enabled"]
        set_badge(target, badge, enabled, actor=request.user)
        messages.success(request, f"{badge.label} is now {'on' if enabled else 'off'} for {target}.")
        return self.back_to_list()


class UserBadgesView(BadgeSwitchView):
    list_page = "accounts:user_search"

    def get_target(self):
        return get_object_or_404(User, username=self.kwargs["username"], role=Role.USER)
