from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import redirect
from django.views.generic import FormView

from apps.accounts.permissions import RegularUserPageMixin, RegularUserRequiredMixin
from apps.core.placeholders import PlaceholderView
from apps.organizations.forms.organizations import OrganizationCreateForm
from apps.organizations.services import create_organization


class OrganizationListView(RegularUserPageMixin, PlaceholderView):
    template_name = "organizations/list/list.html"
    admin_page = "organizations:admin_list"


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


class OrganizationDetailView(PlaceholderView):
    template_name = "organizations/detail/detail.html"


class OrganizationSettingsView(PlaceholderView):
    template_name = "organizations/detail/settings/settings.html"


class OrganizationDeactivateView(PlaceholderView):
    template_name = "organizations/detail/settings/deactivate/deactivate.html"
