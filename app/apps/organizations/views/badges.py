from django.db.models import Q
from django.db.models.functions import Lower
from django.shortcuts import get_object_or_404
from django.views.generic import ListView

from apps.accounts.permissions import AdminRequiredMixin
from apps.accounts.views.users import BadgeSwitchView
from apps.organizations.forms.organizations import OrganizationSearchForm
from apps.organizations.models import Organization


class OrganizationAdminListView(AdminRequiredMixin, ListView):
    template_name = "organizations/admin_list/admin_list.html"
    context_object_name = "organizations"
    paginate_by = 20

    def get_queryset(self):
        self.filter_form = OrganizationSearchForm(self.request.GET)
        self.query = self.filter_form.cleaned_data["q"] if self.filter_form.is_valid() else ""
        organizations = Organization.objects.select_related("owner").order_by(Lower("name"), "pk")
        if self.query:
            organizations = organizations.filter(Q(name__icontains=self.query) | Q(namespace__icontains=self.query))
        return organizations

    def get_context_data(self, **kwargs):
        return super().get_context_data(**kwargs) | {
            "filter_form": self.filter_form,
            "is_filtered": bool(self.query),
        }


class OrganizationBadgesView(BadgeSwitchView):
    list_page = "organizations:admin_list"

    def get_target(self):
        return get_object_or_404(Organization, namespace=self.kwargs["namespace"])
