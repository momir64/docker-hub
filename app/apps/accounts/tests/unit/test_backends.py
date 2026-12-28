from unittest.mock import patch

from django.contrib.auth import authenticate
from django.test import TestCase

from apps.accounts.backends import UsernameOrEmailBackend
from apps.accounts.models import User
from apps.accounts.tests.factories import PASSWORD, UserFactory


class UsernameOrEmailBackendTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = UserFactory(username="alice", email="alice@example.com")
        UserFactory(username="bobby", email="bobby@example.com")

    def authenticate(self, identifier, password=PASSWORD):
        return UsernameOrEmailBackend().authenticate(None, username=identifier, password=password)

    def test_username_and_email_in_any_case(self):
        for identifier in ("alice", "ALICE", "alice@example.com", "Alice@Example.COM"):
            with self.subTest(identifier=identifier):
                self.assertEqual(self.authenticate(identifier), self.user)

    def test_wrong_password_is_refused(self):
        for identifier in ("alice", "alice@example.com"):
            with self.subTest(identifier=identifier):
                self.assertIsNone(self.authenticate(identifier, "wrong-password"))

    def test_unknown_user_is_refused_after_hashing_the_password(self):
        for identifier in ("nobody", "nobody@example.com"):
            with self.subTest(identifier=identifier), patch.object(User, "set_password") as set_password:
                self.assertIsNone(self.authenticate(identifier))
                set_password.assert_called_once_with(PASSWORD)

    def test_missing_credentials_are_refused(self):
        for identifier, password in ((None, PASSWORD), ("", PASSWORD), ("alice@example.com", None)):
            with self.subTest(identifier=identifier, password=password):
                self.assertIsNone(self.authenticate(identifier, password))

    def test_backend_is_registered_after_the_default_one(self):
        cases = (
            ("alice", "django.contrib.auth.backends.ModelBackend"),
            ("alice@example.com", "apps.accounts.backends.UsernameOrEmailBackend"),
        )
        for identifier, backend in cases:
            with self.subTest(identifier=identifier):
                user = authenticate(username=identifier, password=PASSWORD)
                self.assertEqual((user, user.backend), (self.user, backend))
