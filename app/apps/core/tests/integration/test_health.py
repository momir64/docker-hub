from unittest import mock

from django.db import connection
from django.db.utils import OperationalError
from django.test import TestCase
from django.urls import reverse


class HealthTests(TestCase):
    def test_ok_when_the_database_answers(self):
        response = self.client.get(reverse("core:health"))
        self.assertEqual((response.status_code, response.content), (200, b"ok"))

    def test_unavailable_when_the_database_is_down(self):
        database_down = mock.patch.object(connection, "cursor", side_effect=OperationalError)
        with database_down, self.assertLogs("apps.core", "ERROR") as logs:
            response = self.client.get(reverse("core:health"))
        self.assertEqual((response.status_code, response.content), (503, b"database unavailable"))
        failure, line = logs.records
        self.assertEqual((failure.getMessage(), failure.exc_info[0]), ("Health check failed", OperationalError))
        self.assertEqual(line.getMessage(), "GET '/health/' 503")
