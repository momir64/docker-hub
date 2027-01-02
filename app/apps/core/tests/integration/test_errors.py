from unittest import mock

from django.conf import settings
from django.test import Client, SimpleTestCase, TestCase
from django.urls import reverse

from apps.accounts.tests.factories import UserFactory


class NotFoundTests(TestCase):
    def test_visitor(self):
        response = self.client.get("/no-such-page/")
        self.assertContains(response, "404 Not found", status_code=404)
        self.assertTemplateUsed(response, "common/errors/404.html")

    def test_signed_in_user_keeps_the_sidebar(self):
        user = UserFactory()
        self.client.force_login(user)
        self.assertContains(self.client.get("/no-such-page/"), user.username, status_code=404)


class CsrfFailureTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

    def assert_forbidden_page(self, response):
        self.assertContains(response, "403 Forbidden", status_code=403)
        self.assertTemplateUsed(response, "common/errors/403.html")

    def test_visitor(self):
        self.assert_forbidden_page(self.client.post(reverse("accounts:login")))

    def test_signed_in_user_keeps_the_sidebar(self):
        user = UserFactory()
        self.client.force_login(user)
        response = self.client.post(reverse("accounts:logout"))
        self.assert_forbidden_page(response)
        self.assertContains(response, user.username, status_code=403)


class ServerErrorTests(SimpleTestCase):
    """SimpleTestCase forbids database queries, so a page that needs one could not be rendered here."""

    def setUp(self):
        self.client.raise_request_exception = False

    def assert_error_page(self, response):
        self.assertContains(response, "500 Server error", status_code=500)
        self.assertTemplateUsed(response, "common/errors/500.html")
        self.assertNotContains(response, "c-sidebar-nav", status_code=500)

    def test_error_in_a_view(self):
        with mock.patch("apps.core.views.home.HomeView.dispatch", side_effect=RuntimeError("secret detail")):
            response = self.client.get(reverse("core:home"))
        self.assert_error_page(response)
        self.assertNotContains(response, "secret detail", status_code=500)

    def test_signed_in_visitor_while_the_database_is_down(self):
        self.client.cookies[settings.SESSION_COOKIE_NAME] = "a" * 32
        self.assert_error_page(self.client.get(reverse("core:home")))
