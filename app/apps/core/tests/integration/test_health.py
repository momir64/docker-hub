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
        with mock.patch.object(connection, "cursor", side_effect=OperationalError):
            response = self.client.get(reverse("core:health"))
        self.assertEqual((response.status_code, response.content), (503, b"database unavailable"))
