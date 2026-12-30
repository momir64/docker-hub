from django.test import TestCase

from apps.accounts.forms.auth import RegistrationForm
from apps.accounts.tests.factories import PASSWORD, UserFactory
from apps.core.namespaces import RESERVED_NAMES
from apps.organizations.tests.factories import OrganizationFactory
from apps.repositories.tests.factories import RepositoryFactory

VALUES = {
    "username": "alice",
    "email": "alice@example.com",
    "first_name": "Alice",
    "last_name": "Smith",
    "password": PASSWORD,
}


class RegistrationFormTests(TestCase):
    def submit(self, **overrides):
        data = VALUES | overrides
        return RegistrationForm({"password_confirmation": data["password"], **data})

    def assert_refused(self, field, code, **overrides):
        form = self.submit(**overrides)
        self.assertFalse(form.is_valid())
        found = {name: [error.code for error in errors] for name, errors in form.errors.as_data().items()}
        self.assertEqual(found, {field: [code]})

    def test_valid_form_holds_the_arguments_of_the_service(self):
        form = self.submit()
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data, VALUES)

    def test_username_and_email_are_lowercased(self):
        form = self.submit(username=" ALICE ", email="Alice@Example.COM")
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual((form.cleaned_data["username"], form.cleaned_data["email"]), ("alice", "alice@example.com"))

    def test_names_are_optional(self):
        form = self.submit(first_name="", last_name="")
        self.assertTrue(form.is_valid(), form.errors)

    def test_other_fields_are_required(self):
        for field in ("username", "email", "password", "password_confirmation"):
            with self.subTest(field=field):
                form = self.submit(**{field: ""})
                self.assertFalse(form.is_valid())
                self.assertTrue(form.has_error(field, "required"))

    def test_username_format(self):
        for username in ("abc", "a" * 31, "al-ice", "al ice", "alice@x", "žikica"):
            with self.subTest(username=username):
                self.assert_refused("username", "invalid_name", username=username)

    def test_reserved_names_are_refused_in_any_case(self):
        for username in (*RESERVED_NAMES, "Admin"):
            with self.subTest(username=username):
                self.assert_refused("username", "reserved_name", username=username)

    def test_name_of_a_user_organization_or_official_repository_is_taken(self):
        UserFactory(username="bobby")
        OrganizationFactory(namespace="acme")
        RepositoryFactory(official=True, name="nginx")
        for username in ("bobby", "BOBBY", "acme", "nginx"):
            with self.subTest(username=username):
                self.assert_refused("username", "name_taken", username=username)

    def test_invalid_and_taken_email(self):
        UserFactory(username="bobby", email="bobby@example.com")
        self.assert_refused("email", "invalid", email="not-an-email")
        for email in ("bobby@example.com", "Bobby@Example.COM"):
            with self.subTest(email=email):
                self.assert_refused("email", "email_taken", email=email)

    def test_password_mismatch(self):
        self.assert_refused("password_confirmation", "password_mismatch", password_confirmation="An0ther-pass-word")

    def test_weak_passwords(self):
        cases = (
            ("password_too_short", "x7!kQ"),
            ("password_too_common", "password123"),
            ("password_entirely_numeric", "8305719264"),
            ("password_too_similar", "alice@example"),
        )
        for code, password in cases:
            with self.subTest(code=code):
                self.assert_refused("password", code, password=password)
