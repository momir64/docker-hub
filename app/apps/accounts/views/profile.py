from django.contrib.auth.mixins import LoginRequiredMixin

from apps.core.placeholders import PlaceholderView


class ProfileView(LoginRequiredMixin, PlaceholderView):
    template_name = "accounts/profile/profile.html"


class ProfileEditView(LoginRequiredMixin, PlaceholderView):
    template_name = "accounts/profile/profile_edit/profile_edit.html"
