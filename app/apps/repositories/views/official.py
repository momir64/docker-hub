from django.views.generic import FormView, ListView

from apps.accounts.permissions import AdminRequiredMixin
from apps.repositories.access import visible_to
from apps.repositories.forms.repositories import OfficialCreateForm, OfficialFilterForm
from apps.repositories.views.repositories import RepositoryCreateMixin


class OfficialListView(AdminRequiredMixin, ListView):
    template_name = "repositories/official_list/official_list.html"
    paginate_by = 12

    def get_queryset(self):
        self.filter_form = OfficialFilterForm(self.request.GET)
        self.filters = self.filter_form.filters
        repos = visible_to(self.request.user).official().filtered(**self.filters)
        return repos.with_star_count().order_by("-updated_at", "-pk")

    def get_context_data(self, **kwargs):
        return super().get_context_data(**kwargs) | {
            "filter_form": self.filter_form,
            "is_filtered": bool(self.filters),
        }


class OfficialCreateView(AdminRequiredMixin, RepositoryCreateMixin, FormView):
    template_name = "repositories/official_list/official_create/official_create.html"
    form_class = OfficialCreateForm
