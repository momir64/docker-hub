from django.contrib.auth.models import AnonymousUser
from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase
from django.urls import reverse

from apps.accounts.middleware import ForcePasswordChangeMiddleware
from apps.accounts.tests.factories import UserFactory

ALLOWED_PATHS = (
    "/accounts/password/",
    "/accounts/logout/",
    "/health/",
    "/registry/token/",
    "/registry/events/",
    "/static/common/assets/css/base.css",
    "/media/logo.png",
)
BLOCKED_PATHS = ("/", "/explore/", "/accounts/profile/", "/accounts/password/other/", "/no-such-page/", "/staticfiles/")


class ForcePasswordChangeMiddlewareTests(SimpleTestCase):
    def send(self, path, user, method="get"):
        request = getattr(RequestFactory(), method)(path)
        request.user = user
        return ForcePasswordChangeMiddleware(lambda request: HttpResponse("ok"))(request)

    def test_flagged_user_reaches_every_allowed_path(self):
        for path in ALLOWED_PATHS:
            with self.subTest(path=path):
                self.assertEqual(self.send(path, UserFactory.build(must_change_password=True)).content, b"ok")

    def test_flagged_user_is_redirected_from_everything_else(self):
        for path in BLOCKED_PATHS:
            for method in ("get", "post"):
                with self.subTest(path=path, method=method):
                    response = self.send(path, UserFactory.build(must_change_password=True), method)
                    self.assertEqual((response.status_code, response.url), (302, reverse("accounts:password_change")))

    def test_anonymous_visitor_and_user_without_the_flag_pass(self):
        for user in (AnonymousUser(), UserFactory.build()):
            for path in ALLOWED_PATHS + BLOCKED_PATHS:
                with self.subTest(user=str(user), path=path):
                    self.assertEqual(self.send(path, user).content, b"ok")
