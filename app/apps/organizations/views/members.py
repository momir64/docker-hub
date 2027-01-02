from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Case, Value, When
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views import View
from django.views.generic import ListView, TemplateView

from apps.accounts.models import Role, User
from apps.core.dialogs import DialogMixin
from apps.organizations.forms.members import MemberSearchForm
from apps.organizations.permissions import OrganizationMemberMixin, OrganizationOwnerMixin
from apps.organizations.services import add_member, remove_member
from apps.organizations.views.organizations import OrganizationPageMixin

SEARCH_RESULTS = 10


class MemberListView(OrganizationMemberMixin, OrganizationPageMixin, ListView):
    template_name = "organizations/detail/members/members.html"
    tab = "members"
    context_object_name = "memberships"
    paginate_by = 25

    def get_queryset(self):
        return self.organization.memberships.select_related("user").order_by("user__username")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if context["is_owner"]:
            context |= self.search_users()
        return context

    def search_users(self):
        """Regular users who are not members yet. Nothing is listed before the owner searches."""
        form = MemberSearchForm(self.request.GET)
        query = form.cleaned_data["q"] if form.is_valid() else ""
        users = []
        if query:
            # The exact username goes first, otherwise longer names that contain it could push it out of the results.
            exact_first = Case(When(username=query.lower(), then=Value(0)), default=Value(1))
            users = (
                User.objects.filter(role=Role.USER, username__icontains=query)
                .exclude(memberships__organization=self.organization)
                .order_by(exact_first, "username")[: SEARCH_RESULTS + 1]
            )
        return {
            "filter_form": form,
            "is_filtered": bool(query),
            "found_users": users[:SEARCH_RESULTS],
            "has_more_users": len(users) > SEARCH_RESULTS,
        }


class MemberAddView(OrganizationOwnerMixin, View):
    def get(self, request, *args, **kwargs):
        # The login page returns here with GET when the session expired before the owner clicked Add.
        return redirect("organizations:members", namespace=self.organization.namespace)

    def post(self, request, *args, **kwargs):
        user = get_object_or_404(User, username=request.POST.get("username", ""))
        try:
            add_member(self.organization, user, actor=request.user)
        except ValidationError as error:
            messages.error(request, error.message)
        else:
            messages.success(request, f"{user.username} has been added to {self.organization}.")
        return redirect("organizations:members", namespace=self.organization.namespace)


class MemberRemoveView(DialogMixin, OrganizationOwnerMixin, TemplateView):
    template_name = "organizations/detail/members/member_remove/member_remove.html"

    def get_context_data(self, **kwargs):
        members = User.objects.filter(memberships__organization=self.organization)
        member = get_object_or_404(members.exclude(pk=self.organization.owner_id), username=self.kwargs["username"])
        return super().get_context_data(**kwargs) | {
            "warning": (
                f"Remove {member.username} from {self.organization}? They also leave all teams of the organization "
                "and lose access to its private repositories. The repositories they created stay."
            ),
            "members_url": reverse("organizations:members", kwargs={"namespace": self.organization.namespace}),
        }

    def post(self, request, *args, **kwargs):
        user = get_object_or_404(User, username=kwargs["username"])
        try:
            remove_member(self.organization, user, actor=request.user)
        except ValidationError as error:
            # For example the member was already removed in another tab.
            messages.error(request, error.message)
        else:
            messages.success(request, f"{user.username} has been removed from {self.organization}.")
        return redirect("organizations:members", namespace=self.organization.namespace)
