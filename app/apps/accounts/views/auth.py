import logging

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.core.exceptions import ValidationError
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.generic import FormView

from apps.accounts.forms.auth import LoginForm, RegistrationForm
from apps.accounts.services import register_user

logger = logging.getLogger(__name__)


@method_decorator([sensitive_post_parameters(), never_cache], name="dispatch")
class RegisterView(FormView):
    form_class = RegistrationForm
    template_name = "accounts/register/register.html"
    success_url = reverse_lazy("core:home")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("core:home")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        try:
            user = register_user(**form.cleaned_data)
        except ValidationError as error:
            form.add_error(None, error)
            return self.form_invalid(form)
        # There are two login backends and the user did not go through either, so the session needs one by name.
        login(self.request, user, backend="django.contrib.auth.backends.ModelBackend")
        messages.success(self.request, f"Welcome, {user.username}. Your account has been created.")
        return super().form_valid(form)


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
