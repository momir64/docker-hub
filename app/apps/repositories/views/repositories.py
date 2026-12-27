from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import redirect
from django.views.generic import FormView, ListView

from apps.accounts.permissions import RegularUserPageMixin, RegularUserRequiredMixin
from apps.core.badges import badges_for
from apps.core.placeholders import PlaceholderView
from apps.repositories.access import visible_to
from apps.repositories.forms.repositories import OWNER_ME, RepositoryCreateForm, RepositoryFilterForm
from apps.repositories.services import create_repository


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


class RepositoryDetailView(PlaceholderView):
    template_name = "repositories/detail/detail.html"


class RepositorySettingsView(PlaceholderView):
    template_name = "repositories/detail/settings/settings.html"


class RepositoryDeleteView(PlaceholderView):
    template_name = "repositories/detail/settings/delete/delete.html"
