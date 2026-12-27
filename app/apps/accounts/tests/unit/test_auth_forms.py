from django.test import TestCase

from apps.accounts.forms.auth import LoginForm
from apps.accounts.tests.factories import PASSWORD, UserFactory


class LoginFormTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = UserFactory(username="alice", email="alice@example.com")

    def submit(self, identifier="alice", password=PASSWORD):
        return LoginForm(None, {"identifier": identifier, "password": password})

    def test_username_and_email_in_any_case_find_the_user(self):
        for identifier in ("alice", "ALICE", " alice ", "alice@example.com", "Alice@Example.COM"):
            with self.subTest(identifier=identifier):
                form = self.submit(identifier)
                self.assertTrue(form.is_valid(), form.errors)
                self.assertEqual(form.get_user(), self.user)

    def test_wrong_password_and_unknown_user_get_the_same_error(self):
        errors = set()
        for identifier, password in (
            ("alice", "wrong-password"),
            ("alice@example.com", "wrong-password"),
            ("nobody", PASSWORD),
            ("nobody@example.com", PASSWORD),
        ):
            with self.subTest(identifier=identifier):
                form = self.submit(identifier, password)
                self.assertFalse(form.is_valid())
                self.assertTrue(form.has_error("__all__", "invalid_login"))
                self.assertIsNone(form.get_user())
                errors.add(str(form.errors))
        self.assertEqual(len(errors), 1)

    def test_spaces_in_the_password_count(self):
        self.assertFalse(self.submit(password=f" {PASSWORD} ").is_valid())

    def test_both_fields_are_required(self):
        for field in ("identifier", "password"):
            with self.subTest(field=field):
                form = self.submit(**{field: ""})
                self.assertFalse(form.is_valid())
                self.assertTrue(form.has_error(field, "required"))
                self.assertFalse(form.non_field_errors())
