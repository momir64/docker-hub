from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.db.utils import OperationalError
from django.test import SimpleTestCase


class WaitForDbTests(SimpleTestCase):
    def wait(self, *outcomes, **options):
        with mock.patch.object(connection, "ensure_connection", side_effect=outcomes) as attempts:
            call_command("wait_for_db", interval=0, stdout=StringIO(), **options)
        return attempts.call_count

    def test_database_available_at_once(self):
        self.assertEqual(self.wait(None), 1)

    def test_database_available_after_two_failures(self):
        self.assertEqual(self.wait(OperationalError(), OperationalError(), None), 3)

    def test_gives_up_after_the_timeout(self):
        with self.assertRaisesMessage(CommandError, "still unavailable") as caught:
            self.wait(OperationalError("connection refused"), timeout=0)
        self.assertEqual(caught.exception.returncode, 1)
