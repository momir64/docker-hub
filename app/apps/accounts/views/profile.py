from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.urls import reverse_lazy
from django.views.generic import FormView, ListView

from apps.accounts.forms.profile import ProfileForm
from apps.accounts.services import update_profile
from apps.repositories.access import visible_to
from apps.repositories.models import Repository


class ProfileView(LoginRequiredMixin, ListView):
    """The list holds the starred repositories, admins have none."""

    template_name = "accounts/profile/profile.html"
    paginate_by = 12

    def get_queryset(self):
        user = self.request.user
        if user.is_admin:
            return Repository.objects.none()
        repos = visible_to(user).starred_by(user)
        return repos.select_related("owner_user", "owner_org").with_star_count().order_by("-updated_at", "-pk")


class ProfileEditView(LoginRequiredMixin, FormView):
    template_name = "accounts/profile/profile_edit/profile_edit.html"
    form_class = ProfileForm
    success_url = reverse_lazy("accounts:profile")

    def get_initial(self):
        user = self.request.user
        return {"first_name": user.first_name, "last_name": user.last_name, "email": user.email, "bio": user.bio}

    def get_form_kwargs(self):
        return super().get_form_kwargs() | {"user": self.request.user}

    def form_valid(self, form):
        try:
            update_profile(self.request.user, **form.cleaned_data)
        except ValidationError as error:
            form.add_error(None, error)
            return self.form_invalid(form)
        messages.success(self.request, "Your profile has been updated.")
        return super().form_valid(form)
