from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models.functions import Lower
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.views.generic import FormView, ListView, TemplateView, View

from apps.accounts.permissions import RegularUserPageMixin, RegularUserRequiredMixin
from apps.core.placeholders import PlaceholderView
from apps.organizations.forms.organizations import OrganizationCreateForm, OrganizationSettingsForm
from apps.organizations.models import Organization
from apps.organizations.permissions import OrganizationMemberMixin, OrganizationOwnerMixin
from apps.organizations.services import create_organization, update_organization

# URL name, label and whether only the owner sees the tab.
TABS = (
    ("detail", "Repositories", False),
    ("members", "Members", False),
    ("teams", "Teams", False),
    ("settings", "Settings", True),
)


class OrganizationListView(RegularUserPageMixin, ListView):
    template_name = "organizations/list/list.html"
    admin_page = "organizations:admin_list"
    context_object_name = "organizations"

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
    """Fills the header and the tabs of `detail.html`. Goes after OrganizationMemberMixin or OrganizationOwnerMixin."""

    tab = None

    def get_context_data(self, **kwargs):
        is_owner = self.organization.owner_id == self.request.user.pk
        tabs = [
            {
                "label": label,
                "url": reverse(f"organizations:{name}", kwargs={"namespace": self.organization.namespace}),
                "active": name == self.tab,
            }
            for name, label, owner_only in TABS
            if is_owner or not owner_only
        ]
        return super().get_context_data(**kwargs) | {
            "organization": self.organization,
            "is_owner": is_owner,
            "tabs": tabs,
        }


class OrganizationDetailView(OrganizationMemberMixin, OrganizationPageMixin, TemplateView):
    template_name = "organizations/detail/detail.html"
    tab = "detail"


class OrganizationImageView(OrganizationMemberMixin, View):
    """The image of an organization, for its members only. Django checks the membership and nginx sends the file."""

    def get(self, request, *args, **kwargs):
        if not self.organization.image:
            raise Http404
        send = self.accelerated if settings.MEDIA_ACCEL_REDIRECT else self.file
        response = send(self.organization.image)
        # The address stays the same when the image changes, so the browser must ask every time.
        response["Cache-Control"] = "private, no-cache"
        return response

    def accelerated(self, image):
        response = HttpResponse(headers={"X-Accel-Redirect": f"/protected-media/{image.name}"})
        # nginx sets the type from the extension of the file.
        del response["Content-Type"]
        return response

    def file(self, image):
        try:
            return FileResponse(image.open())
        except FileNotFoundError as error:
            raise Http404 from error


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
