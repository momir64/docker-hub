from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.db.models.functions import Lower
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.views.generic import FormView, ListView, View

from apps.accounts.permissions import RegularUserPageMixin, RegularUserRequiredMixin
from apps.core.placeholders import PlaceholderView
from apps.organizations.forms.organizations import OrganizationCreateForm
from apps.organizations.models import Organization
from apps.organizations.services import create_organization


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


class OrganizationDetailView(PlaceholderView):
    template_name = "organizations/detail/detail.html"


class OrganizationImageView(LoginRequiredMixin, View):
    """The image of an organization, for its members only. Django checks the membership and nginx sends the file."""

    def get(self, request, *args, **kwargs):
        organizations = Organization.objects.filter(memberships__user=request.user)
        organization = get_object_or_404(organizations, namespace=kwargs["namespace"])
        if not organization.image:
            raise Http404
        send = self.accelerated if settings.MEDIA_ACCEL_REDIRECT else self.file
        response = send(organization.image)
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


class OrganizationSettingsView(PlaceholderView):
    template_name = "organizations/detail/settings/settings.html"


class OrganizationDeactivateView(PlaceholderView):
    template_name = "organizations/detail/settings/deactivate/deactivate.html"
