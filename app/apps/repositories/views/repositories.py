from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.shortcuts import redirect
from django.urls import reverse
from django.views.generic import FormView, ListView, TemplateView

from apps.accounts.permissions import RegularUserPageMixin, RegularUserRequiredMixin
from apps.core.dialogs import DialogMixin, confirm_name_error
from apps.registry.exceptions import RegistryError
from apps.repositories.access import AccessLevel, require_access, visible_to
from apps.repositories.commands import docker_commands
from apps.repositories.forms.repositories import (
    OWNER_ME,
    RepositoryCreateForm,
    RepositoryFilterForm,
    RepositorySettingsForm,
)
from apps.repositories.lookups import get_repository
from apps.repositories.services import can_star, create_repository, delete_repository, update_repository

# URL name, label and the access that shows the tab.
TABS = (
    ("detail", "Overview", AccessLevel.READ),
    ("tags", "Tags", AccessLevel.READ),
    ("settings", "Settings", AccessLevel.ADMIN),
)

LATEST_TAGS = 5


class RepositoryHomeView(RegularUserPageMixin, ListView):
    template_name = "repositories/mine/mine.html"
    admin_page = "repositories:official_list"
    paginate_by = 12

    def get_queryset(self):
        user = self.request.user
        self.filter_form = RepositoryFilterForm(self.request.GET, user=user)
        self.filters = self.filter_form.filters
        repos = visible_to(user).belonging_to(user).filtered(**self.filters)
        return repos.select_related("owner_user", "owner_org").with_star_count().order_by("-updated_at", "-pk")

    def get_context_data(self, **kwargs):
        return super().get_context_data(**kwargs) | {
            "filter_form": self.filter_form,
            "is_filtered": bool(self.filters),
        }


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


class RepositoryAccessMixin:
    """Loads the repository of the URL and checks the access.

    A page that changes something puts LoginRequiredMixin first, so anonymous visitors get the login page and not 403.
    """

    required_access = AccessLevel.READ

    def dispatch(self, request, *args, **kwargs):
        self.repo = get_repository(owner=kwargs.get("owner"), name=kwargs["name"])
        self.access = require_access(request.user, self.repo, self.required_access)
        return super().dispatch(request, *args, **kwargs)

    def page_url(self, page, **kwargs):
        """URL of a page of this repository, `page` is the URL name without the prefix of official repositories."""
        prefix = "official_" if self.repo.is_official else ""
        repo_kwargs = {key: self.kwargs[key] for key in ("owner", "name") if key in self.kwargs}
        return reverse(f"repositories:{prefix}{page}", kwargs=repo_kwargs | kwargs)

    def get_context_data(self, **kwargs):
        return super().get_context_data(**kwargs) | {"repo": self.repo}


class RepositoryPageMixin(RepositoryAccessMixin):
    """Fills the header and the tabs of `detail.html`."""

    tab = None

    def get_context_data(self, **kwargs):
        tabs = [
            {
                "label": label,
                "url": self.page_url(name),
                "active": name == self.tab,
            }
            for name, label, level in TABS
            if self.access >= level
        ]
        return super().get_context_data(**kwargs) | {"tabs": tabs}


class RepositoryDetailView(RepositoryPageMixin, TemplateView):
    template_name = "repositories/detail/detail.html"
    tab = "detail"

    def get_context_data(self, **kwargs):
        user = self.request.user
        latest_tags = list(self.repo.tags.sorted_by("newest")[:LATEST_TAGS])
        is_starred = user.is_authenticated and self.repo.stars.filter(user=user).exists()
        return super().get_context_data(**kwargs) | {
            "commands": docker_commands(self.repo, self._pull_tag(latest_tags)),
            "star_count": self.repo.stars.count(),
            "is_starred": is_starred,
            "star_url": self.page_url("star") if is_starred or can_star(user, self.repo) else None,
            "latest_tags": latest_tags,
            "tag_count": self.repo.tags.count(),
            "tags_url": self.page_url("tags"),
            "is_member": self._is_member(),
        }

    def _pull_tag(self, latest_tags):
        """`latest` like the Docker CLI, or the newest tag of a repository that has only other tags."""
        if not latest_tags or self.repo.tags.filter(name="latest").exists():
            return "latest"
        return latest_tags[0].name

    def _is_member(self):
        user, organization = self.request.user, self.repo.owner_org
        return bool(organization and user.is_authenticated and organization.memberships.filter(user=user).exists())


class RepositorySettingsView(LoginRequiredMixin, RepositoryPageMixin, FormView):
    template_name = "repositories/detail/settings/settings.html"
    form_class = RepositorySettingsForm
    required_access = AccessLevel.ADMIN
    tab = "settings"

    def get_initial(self):
        return {"name": self.repo.name, "description": self.repo.description, "visibility": self.repo.visibility}

    def get_context_data(self, **kwargs):
        return super().get_context_data(**kwargs) | {"delete_url": self.page_url("delete")}

    def form_valid(self, form):
        data = form.cleaned_data
        update_repository(self.repo, description=data["description"], visibility=data["visibility"])
        messages.success(self.request, f"Repository {self.repo} has been updated.")
        return redirect(self.repo)


class RepositoryDeleteView(DialogMixin, LoginRequiredMixin, RepositoryAccessMixin, TemplateView):
    template_name = "repositories/detail/settings/delete/delete.html"
    required_access = AccessLevel.ADMIN

    def get_context_data(self, **kwargs):
        return super().get_context_data(**kwargs) | {
            "warning": f"Delete {self.repo} with all its images, tags and stars? This cannot be undone.",
            "settings_url": self.page_url("settings"),
        }

    def post(self, request, *args, **kwargs):
        if error := confirm_name_error(request, self.repo.name):
            return self.render_to_response(self.get_context_data(error=error))
        try:
            delete_repository(self.repo)
        except RegistryError:
            return self.render_to_response(self.get_context_data(registry_failed=True), status=503)
        messages.success(request, f"Repository {self.repo} has been deleted.")
        return redirect("repositories:official_list" if self.repo.is_official else "repositories:mine")
