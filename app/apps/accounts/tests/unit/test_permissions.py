from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.views import View

from apps.accounts import permissions
from apps.accounts.tests.factories import UserFactory


def ok(request):
    return HttpResponse("ok")


class OkView(View):
    def get(self, request):
        return ok(request)


class RegularUserPage(permissions.RegularUserPageMixin, OkView):
    admin_page = "repositories:official_list"


CASES = (
    (permissions.admin_required, permissions.AdminRequiredMixin, {"admin", "super_admin"}),
    (permissions.super_admin_required, permissions.SuperAdminRequiredMixin, {"super_admin"}),
    (permissions.regular_user_required, permissions.RegularUserRequiredMixin, {"user"}),
)


class RolePermissionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.actors = {
            "anonymous": AnonymousUser(),
            "user": UserFactory(),
            "admin": UserFactory(admin=True),
            "super_admin": UserFactory(super_admin=True),
        }

    def views(self, decorator, mixin):
        return decorator(ok), type("Guarded", (mixin, OkView), {}).as_view()

    def test_every_guard_for_the_four_actors(self):
        for decorator, mixin, allowed in CASES:
            for view in self.views(decorator, mixin):
                for actor, user in self.actors.items():
                    with self.subTest(mixin=mixin.__name__, actor=actor):
                        request = RequestFactory().get("/private/?page=2")
                        request.user = user
                        if actor == "anonymous":
                            response = view(request)
                            self.assertEqual(response.status_code, 302)
                            self.assertIn("/accounts/login/?next=/private/%3Fpage%3D2", response.url)
                        elif actor in allowed:
                            self.assertEqual(view(request).status_code, 200)
                        else:
                            with self.assertRaises(PermissionDenied), self.assertLogs(permissions.logger, "WARNING"):
                                view(request)

    def test_refused_request_is_logged_with_its_context(self):
        request = RequestFactory().get("/private/")
        request.user = self.actors["user"]
        with self.assertRaises(PermissionDenied), self.assertLogs(permissions.logger, "WARNING") as logs:
            permissions.admin_required(ok)(request)
        record = logs.records[0]
        self.assertEqual(record.getMessage(), "Forbidden")
        self.assertEqual(
            (record.user, record.path, record.required_roles),
            (request.user.username, "/private/", "ADMIN,SUPER_ADMIN"),
        )

    def test_page_of_regular_users_sends_admins_to_their_own_page(self):
        login = f"{reverse('accounts:login')}?next=/private/"
        admin_page = reverse("repositories:official_list")
        cases = (
            ("anonymous", 302, login),
            ("user", 200, None),
            ("admin", 302, admin_page),
            ("super_admin", 302, admin_page),
        )
        for actor, status, location in cases:
            with self.subTest(actor=actor), self.assertNoLogs(permissions.logger, "WARNING"):
                request = RequestFactory().get("/private/")
                request.user = self.actors[actor]
                response = RegularUserPage.as_view()(request)
                self.assertEqual((response.status_code, response.get("Location")), (status, location))
