from apps.core.placeholders import PlaceholderView


class RegisterView(PlaceholderView):
    template_name = "accounts/register/register.html"


class LoginView(PlaceholderView):
    template_name = "accounts/login/login.html"


class LogoutView(PlaceholderView):
    pass
