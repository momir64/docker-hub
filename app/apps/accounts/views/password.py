import logging

from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.urls import reverse_lazy

from apps.accounts.forms.password import PasswordChangeForm

logger = logging.getLogger(__name__)


class PasswordChangeView(auth_views.PasswordChangeView):
    form_class = PasswordChangeForm
    template_name = "accounts/password_change/password_change.html"
    success_url = reverse_lazy("core:home")

    def form_valid(self, form):
        response = super().form_valid(form)
        logger.info("Password changed", extra={"user": self.request.user.username})
        messages.success(self.request, "Your password has been changed.")
        return response
