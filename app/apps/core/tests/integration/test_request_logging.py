import logging
from unittest import mock

from django.conf import settings
from django.db import InterfaceError, OperationalError
from django.http import HttpResponse
from django.test import RequestFactory, TestCase, override_settings
from django.urls import path

from apps.accounts.tests.factories import UserFactory
from apps.core.json_logging import RequestUserFilter, current_user
from apps.core.middleware import RequestLoggingMiddleware

LOGGER = "apps.core.middleware"


def noted(request):
    logging.getLogger("apps.core.tests").info("Inside the view")
    return HttpResponse()


def broken(request):
    raise ValueError("broken view")


urlpatterns = [path("noted/", noted), path("broken/", broken)]


class RequestLineTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = UserFactory(username="alice")

    def logged(self, request, status=200):
        middleware = RequestLoggingMiddleware(lambda request: HttpResponse(status=status))
        with self.assertLogs(LOGGER, "INFO") as logs:
            middleware(request)
        return logs.records[0]

    def test_is_registered_first(self):
        self.assertEqual(settings.MIDDLEWARE[0], "apps.core.middleware.RequestLoggingMiddleware")

    def test_fields_without_the_query_string(self):
        with self.assertLogs(LOGGER, "INFO") as logs:
            self.client.get("/?token=secret")
        (record,) = logs.records
        self.assertEqual(record.getMessage(), "GET '/' 200")
        self.assertEqual(
            (record.method, record.path, record.status, record.user, record.client_ip),
            ("GET", "/", 200, "-", "127.0.0.1"),
        )
        self.assertGreaterEqual(record.duration_ms, 0)

    def test_signed_in_user(self):
        self.client.force_login(self.alice)
        with self.assertLogs(LOGGER, "INFO") as logs:
            self.client.get("/repositories/")
        self.assertEqual(logs.records[0].user, "alice")

    def test_level_follows_the_status(self):
        cases = {200: "INFO", 302: "INFO", 400: "WARNING", 404: "WARNING", 500: "ERROR", 503: "ERROR"}
        for status, level in cases.items():
            with self.subTest(status=status):
                self.assertEqual(self.logged(RequestFactory().get("/"), status).levelname, level)

    def test_client_ip(self):
        cases = (
            ({"X-Real-IP": "10.0.0.1", "X-Forwarded-For": "10.0.0.2"}, "10.0.0.1"),
            ({"X-Forwarded-For": "10.0.0.2, 10.0.0.3"}, "10.0.0.2"),
            ({}, "127.0.0.1"),
        )
        for headers, expected in cases:
            with self.subTest(headers=headers):
                self.assertEqual(self.logged(RequestFactory().get("/", headers=headers)).client_ip, expected)

    def test_static_media_and_health_are_skipped(self):
        for skipped in ("/static/common/assets/css/base.css", "/media/orgs/logo.png", "/health/"):
            with self.subTest(path=skipped), self.assertNoLogs(LOGGER):
                self.client.get(skipped)

    def test_a_skipped_path_is_logged_when_it_fails(self):
        for skipped in ("/static/common/assets/css/base.css", "/media/orgs/logo.png", "/health/"):
            with self.subTest(path=skipped):
                self.assertEqual(self.logged(RequestFactory().get(skipped), 503).levelname, "ERROR")

    def test_a_skipped_path_does_not_read_the_user(self):
        self.client.force_login(self.alice)
        with self.assertNumQueries(1):
            response = self.client.get("/health/")
        self.assertNotIn("Cookie", response.get("Vary", ""))

    def test_database_that_cannot_tell_the_user(self):
        for error in (OperationalError, InterfaceError):
            with self.subTest(error=error.__name__):
                request = RequestFactory().get("/")
                request.user = mock.Mock(get_username=mock.Mock(side_effect=error))
                self.assertEqual(self.logged(request, 500).user, "-")


@override_settings(ROOT_URLCONF=__name__)
class RequestContextTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = UserFactory(username="alice")

    def users_of_the_lines(self):
        records = []
        handler = logging.Handler()
        handler.emit = records.append
        handler.addFilter(RequestUserFilter())
        logger = logging.getLogger("apps")
        logger.addHandler(handler)
        self.addCleanup(logger.removeHandler, handler)
        self.client.get("/noted/")
        return [record.user for record in records]

    def test_every_line_of_a_request_carries_the_anonymous_user(self):
        self.assertEqual(self.users_of_the_lines(), ["-", "-"])

    def test_every_line_of_a_request_carries_the_signed_in_user(self):
        self.client.force_login(self.alice)
        self.assertEqual(self.users_of_the_lines(), ["alice", "alice"])
        self.assertIsNone(current_user.get())

    def test_server_error_keeps_its_traceback(self):
        self.client.raise_request_exception = False
        with self.assertLogs("django.request", "ERROR") as errors, self.assertLogs(LOGGER, "INFO") as logs:
            self.assertEqual(self.client.get("/broken/").status_code, 500)
        self.assertIs(errors.records[0].exc_info[0], ValueError)
        self.assertEqual((logs.records[0].levelname, logs.records[0].status), ("ERROR", 500))
