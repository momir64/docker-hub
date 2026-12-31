from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models.functions import Lower
from django.shortcuts import redirect
from django.urls import reverse
from django.views.generic import FormView, ListView, TemplateView

from apps.accounts.permissions import RegularUserPageMixin, RegularUserRequiredMixin
from apps.core.placeholders import PlaceholderView
from apps.organizations.forms.organizations import OrganizationCreateForm, OrganizationSettingsForm
from apps.organizations.models import Organization
from apps.organizations.permissions import OrganizationMixin, OrganizationOwnerMixin, is_member
from apps.organizations.services import create_organization, update_organization

# URL name, label and who sees the tab.
TABS = (
    ("detail", "Repositories", "everyone"),
    ("members", "Members", "members"),
    ("teams", "Teams", "members"),
    ("settings", "Settings", "owner"),
)


class OrganizationListView(RegularUserPageMixin, ListView):
    template_name = "organizations/list/list.html"
    admin_page = "organizations:admin_list"
    context_object_name = "organizations"
    paginate_by = 12

    def get_queryset(self):
        return Organization.objects.filter(memberships__user=self.request.user).order_by(Lower("name"), "pk")


class OrganizationCreateView(RegularUserRequiredMixin, FormView):
    template_name = "organizations/list/create/create.html"
    form_class = OrganizationCreateForm

    def form_valid(self, form):
        try:
            organization = create_organization(owner=self.request.user, **form.cleaned_data)
        except ValidationError as error:
            form.add_error(None, error)
            return self.form_invalid(form)
        messages.success(self.request, f"Organization {organization} has been created.")
        return redirect("organizations:detail", namespace=organization.namespace)


class OrganizationPageMixin:
    """Fills the header and the tabs of `detail.html`. Goes after a mixin of `permissions.py`."""

    tab = None

    def get_context_data(self, **kwargs):
        is_owner = self.organization.owner_id == self.request.user.pk
        shown = {"everyone": True, "members": is_member(self.request.user, self.organization), "owner": is_owner}
        tabs = [
            {
                "label": label,
                "url": reverse(f"organizations:{name}", kwargs={"namespace": self.organization.namespace}),
                "active": name == self.tab,
            }
            for name, label, viewers in TABS
            if shown[viewers]
        ]
        return super().get_context_data(**kwargs) | {
            "organization": self.organization,
            "is_owner": is_owner,
            "tabs": tabs,
        }


class OrganizationDetailView(OrganizationMixin, OrganizationPageMixin, TemplateView):
    template_name = "organizations/detail/detail.html"
    tab = "detail"


class OrganizationSettingsView(OrganizationOwnerMixin, OrganizationPageMixin, FormView):
    template_name = "organizations/detail/settings/settings.html"
    form_class = OrganizationSettingsForm
    tab = "settings"

    def get_initial(self):
        return {"name": self.organization.name, "description": self.organization.description}

    def get_form_kwargs(self):
        return super().get_form_kwargs() | {"has_image": bool(self.organization.image)}

    def form_valid(self, form):
        try:
            update_organization(self.organization, **form.cleaned_data)
        except ValidationError as error:
            form.add_error(None, error)
            return self.form_invalid(form)
        messages.success(self.request, f"Organization {self.organization} has been updated.")
        return redirect("organizations:detail", namespace=self.organization.namespace)


class OrganizationDeactivateView(OrganizationOwnerMixin, PlaceholderView):
    template_name = "organizations/detail/settings/deactivate/deactivate.html"
