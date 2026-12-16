from unittest import mock

from django.db import connection
from django.test import TestCase
from django.urls import reverse


class HealthTests(TestCase):
    def test_ok_when_the_database_answers(self):
        response = self.client.get(reverse("core:health"))
        self.assertEqual((response.status_code, response.content), (200, b"ok"))

    def test_server_error_when_the_database_is_down(self):
        with mock.patch.object(connection, "ensure_connection", side_effect=OSError):
            response = self.client.get(reverse("core:health"))
        self.assertGreaterEqual(response.status_code, 500)
