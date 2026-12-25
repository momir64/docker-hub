from apps.core.placeholders import PlaceholderView


class ProfileView(PlaceholderView):
    template_name = "accounts/profile/profile.html"


class ProfileEditView(PlaceholderView):
    template_name = "accounts/profile/profile_edit/profile_edit.html"
