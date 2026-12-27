import logging

from django.contrib.auth import views as auth_views
from django.shortcuts import redirect

from apps.accounts.forms.auth import LoginForm
from apps.core.placeholders import PlaceholderView

logger = logging.getLogger(__name__)


class RegisterView(PlaceholderView):
    template_name = "accounts/register/register.html"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("core:home")
        return super().dispatch(request, *args, **kwargs)


class LoginView(auth_views.LoginView):
    form_class = LoginForm
    template_name = "accounts/login/login.html"
    redirect_authenticated_user = True

    def form_valid(self, form):
        response = super().form_valid(form)
        logger.info("Login", extra={"user": self.request.user.username})
        return response

    def form_invalid(self, form):
        if form.non_field_errors():
            logger.warning("Login failed for %r", form.cleaned_data.get("identifier"))
        return super().form_invalid(form)


class LogoutView(auth_views.LogoutView):
    def post(self, request, *args, **kwargs):
        username = request.user.get_username()
        response = super().post(request, *args, **kwargs)
        if username:
            logger.info("Logout", extra={"user": username})
        return response
