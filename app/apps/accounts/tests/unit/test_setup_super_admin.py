import tempfile
from io import StringIO
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from apps.accounts.management.commands import setup_super_admin
from apps.accounts.models import Role, User
from apps.accounts.tests.factories import UserFactory
from apps.organizations.tests.factories import OrganizationFactory


class SetupSuperAdminTests(TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "nested" / "secrets" / "password.txt"
        overrides = override_settings(
            SUPER_ADMIN_USERNAME="superadmin",
            SUPER_ADMIN_EMAIL="superadmin@example.com",
            SUPER_ADMIN_PASSWORD_FILE=str(self.path),
        )
        overrides.enable()
        self.addCleanup(overrides.disable)

    def run_command(self):
        stdout, stderr = StringIO(), StringIO()
        call_command("setup_super_admin", stdout=stdout, stderr=stderr)
        return stdout.getvalue() + stderr.getvalue()

    def test_creates_the_account_and_a_file_with_its_password(self):
        self.run_command()
        user = User.objects.get(role=Role.SUPER_ADMIN)
        password = self.path.read_text(encoding="utf-8")
        self.assertEqual((user.username, user.email), ("superadmin", "superadmin@example.com"))
        self.assertTrue(user.must_change_password)
        self.assertGreaterEqual(len(password), 20)
        self.assertTrue(user.check_password(password))
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_second_run_changes_neither_the_account_nor_the_file(self):
        self.run_command()
        before = (User.objects.get().password, self.path.read_bytes())
        self.assertIn("already exists", self.run_command())
        self.assertEqual((User.objects.get().password, self.path.read_bytes()), before)

    def test_existing_super_admin_does_not_get_a_new_file(self):
        UserFactory(super_admin=True)
        self.run_command()
        self.assertFalse(self.path.exists())

    def test_password_is_not_in_the_output_or_the_logs(self):
        with self.assertLogs(level="DEBUG") as logs:
            output = self.run_command()
        self.assertIn("Super admin created", [record.getMessage() for record in logs.records])
        self.assertNotIn(self.path.read_text(encoding="utf-8"), output + "".join(logs.output))

    def test_taken_username_or_email_is_an_error(self):
        cases = (
            ("username", "superadmin", "This username is already taken."),
            ("email", "superadmin@example.com", "An account with this email already exists."),
        )
        for field, value, message in cases:
            with self.subTest(field=field):
                user = UserFactory(**{field: value})
                with self.assertRaisesMessage(CommandError, message) as caught:
                    self.run_command()
                self.assertEqual(caught.exception.returncode, 1)
                self.assertFalse(self.path.exists())
                user.delete()

    def test_username_of_an_organization_is_an_error(self):
        OrganizationFactory(namespace="superadmin")
        with self.assertRaisesMessage(CommandError, "This username is already taken."):
            self.run_command()
        self.assertFalse(User.objects.filter(role=Role.SUPER_ADMIN).exists())

    def test_invalid_username_or_email_is_an_error(self):
        cases = (
            ("SUPER_ADMIN_USERNAME", "Bad Name!"),
            ("SUPER_ADMIN_USERNAME", "a" * 31),
            ("SUPER_ADMIN_USERNAME", ""),
            ("SUPER_ADMIN_EMAIL", "not-an-email"),
            ("SUPER_ADMIN_EMAIL", "a@" + "b" * 60 + ("." + "c" * 60) * 4 + ".com"),
            ("SUPER_ADMIN_EMAIL", ""),
        )
        for setting, value in cases:
            with self.subTest(setting=setting, value=value), override_settings(**{setting: value}):
                with self.assertRaisesMessage(CommandError, setting) as caught:
                    self.run_command()
                self.assertEqual(caught.exception.returncode, 1)
                self.assertFalse(User.objects.exists())
                self.assertFalse(self.path.exists())

    def test_invalid_settings_do_not_matter_once_the_account_exists(self):
        self.run_command()
        with override_settings(SUPER_ADMIN_USERNAME="Bad Name!", SUPER_ADMIN_EMAIL="not-an-email"):
            self.assertIn("already exists", self.run_command())

    def test_failed_write_leaves_no_account_and_no_temporary_file(self):
        with mock.patch.object(setup_super_admin.os, "replace", side_effect=PermissionError(13, "Permission denied")):
            with self.assertRaisesMessage(CommandError, "Cannot write the password file"):
                self.run_command()
        self.assertFalse(User.objects.exists())
        self.assertEqual(list(self.path.parent.iterdir()), [])
