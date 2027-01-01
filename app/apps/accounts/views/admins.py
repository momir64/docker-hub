from django.contrib import messages
from django.core.exceptions import ValidationError
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.generic import FormView, ListView

from apps.accounts.forms.admins import AdminCreateForm
from apps.accounts.models import Role, User
from apps.accounts.permissions import SuperAdminRequiredMixin
from apps.accounts.services import create_admin


class AdminListView(SuperAdminRequiredMixin, ListView):
    template_name = "accounts/admin_list/admin_list.html"
    queryset = User.objects.filter(role__in=(Role.ADMIN, Role.SUPER_ADMIN)).order_by("username")
    context_object_name = "admins"
    paginate_by = 25


@method_decorator([sensitive_post_parameters(), never_cache], name="dispatch")
class AdminCreateView(SuperAdminRequiredMixin, FormView):
    template_name = "accounts/admin_list/admin_create/admin_create.html"
    form_class = AdminCreateForm
    success_url = reverse_lazy("accounts:admin_list")

    def form_valid(self, form):
        try:
            admin = create_admin(creator=self.request.user, **form.cleaned_data)
        except ValidationError as error:
            form.add_error(None, error)
            return self.form_invalid(form)
        messages.success(self.request, f"Administrator {admin.username} has been created.")
        return super().form_valid(form)
