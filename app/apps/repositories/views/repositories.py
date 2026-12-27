from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.shortcuts import redirect
from django.urls import reverse
from django.views.generic import FormView, ListView, TemplateView

from apps.accounts.permissions import RegularUserPageMixin, RegularUserRequiredMixin
from apps.core.badges import badges_for
from apps.core.placeholders import PlaceholderView
from apps.repositories.access import AccessLevel, require_access, visible_to
from apps.repositories.commands import docker_commands
from apps.repositories.forms.repositories import (
    OWNER_ME,
    RepositoryCreateForm,
    RepositoryFilterForm,
    RepositorySettingsForm,
)
from apps.repositories.lookups import get_repository
from apps.repositories.services import create_repository, update_repository

# URL name, label and the access that shows the tab.
TABS = (
    ("detail", "Overview", AccessLevel.READ),
    ("tags", "Tags", AccessLevel.READ),
    ("settings", "Settings", AccessLevel.ADMIN),
)


class RepositoryHomeView(RegularUserPageMixin, ListView):
    template_name = "repositories/mine/mine.html"
    admin_page = "repositories:official_list"
    paginate_by = 12

    def get_queryset(self):
        user = self.request.user
        self.filter_form = RepositoryFilterForm(self.request.GET, user=user)
        self.filters = self.filter_form.filters
        repos = visible_to(user).belonging_to(user).filtered(**self.filters)
        return repos.select_related("owner_user", "owner_org").order_by("-updated_at", "-pk")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        rows = [(repo, badges_for(repo)) for repo in context["page_obj"]]
        return context | {"rows": rows, "filter_form": self.filter_form, "is_filtered": bool(self.filters)}


class RepositoryCreateView(RegularUserRequiredMixin, FormView):
    template_name = "repositories/mine/create/create.html"
    form_class = RepositoryCreateForm

    def get_initial(self):
        return {"owner": self.request.GET.get("owner", OWNER_ME)}

    def get_form_kwargs(self):
        return super().get_form_kwargs() | {"user": self.request.user}

    def form_valid(self, form):
        try:
            repo = create_repository(creator=self.request.user, **form.cleaned_data)
        except ValidationError as error:
            form.add_error(None, error)
            return self.form_invalid(form)
        messages.success(self.request, f"Repository {repo} has been created.")
        return redirect(repo)


class RepositoryPageMixin:
    """Loads the repository of the URL, checks the access and fills the header and the tabs of `detail.html`.

    A page that changes something puts LoginRequiredMixin first, so anonymous visitors get the login page and not 403.
    """

    required_access = AccessLevel.READ
    tab = None

    def dispatch(self, request, *args, **kwargs):
        # Subpages can have more arguments in their URL, such as the tag.
        self.repo_kwargs = {key: kwargs[key] for key in ("owner", "name") if key in kwargs}
        self.repo = get_repository(**self.repo_kwargs)
        self.access = require_access(request.user, self.repo, self.required_access)
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        prefix = "official_" if self.repo.is_official else ""
        tabs = [
            {
                "label": label,
                "url": reverse(f"repositories:{prefix}{name}", kwargs=self.repo_kwargs),
                "active": name == self.tab,
            }
            for name, label, level in TABS
            if self.access >= level
        ]
        return super().get_context_data(**kwargs) | {"repo": self.repo, "badges": badges_for(self.repo), "tabs": tabs}


class RepositoryDetailView(RepositoryPageMixin, TemplateView):
    template_name = "repositories/detail/detail.html"
    tab = "detail"

    def get_context_data(self, **kwargs):
        return super().get_context_data(**kwargs) | {
            "commands": docker_commands(self.repo),
            "star_count": self.repo.stars.count(),
            "is_member": self._is_member(),
        }

    def _is_member(self):
        user, organization = self.request.user, self.repo.owner_org
        return bool(organization and user.is_authenticated and organization.memberships.filter(user=user).exists())


class RepositorySettingsView(LoginRequiredMixin, RepositoryPageMixin, FormView):
    template_name = "repositories/detail/settings/settings.html"
    form_class = RepositorySettingsForm
    required_access = AccessLevel.ADMIN
    tab = "settings"

    def get_initial(self):
        return {"description": self.repo.description, "visibility": self.repo.visibility}

    def form_valid(self, form):
        update_repository(self.repo, **form.cleaned_data)
        messages.success(self.request, f"Repository {self.repo} has been updated.")
        return redirect(self.repo)


class RepositoryDeleteView(PlaceholderView):
    template_name = "repositories/detail/settings/delete/delete.html"
