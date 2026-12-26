import logging
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

from apps.accounts.models import Role

logger = logging.getLogger(__name__)


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if request.user.role not in roles:
                logger.warning(
                    "Forbidden",
                    extra={"user": request.user.username, "path": request.path, "required_roles": ",".join(roles)},
                )
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


admin_required = role_required(Role.ADMIN, Role.SUPER_ADMIN)
super_admin_required = role_required(Role.SUPER_ADMIN)
regular_user_required = role_required(Role.USER)


class RoleRequiredMixin:
    roles = ()

    def dispatch(self, request, *args, **kwargs):
        return role_required(*self.roles)(super().dispatch)(request, *args, **kwargs)


class AdminRequiredMixin(RoleRequiredMixin):
    roles = (Role.ADMIN, Role.SUPER_ADMIN)


class SuperAdminRequiredMixin(RoleRequiredMixin):
    roles = (Role.SUPER_ADMIN,)


class RegularUserRequiredMixin(RoleRequiredMixin):
    roles = (Role.USER,)


class RegularUserPageMixin(RegularUserRequiredMixin):
    admin_page = None

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.is_admin:
            return redirect(self.admin_page)
        return super().dispatch(request, *args, **kwargs)
