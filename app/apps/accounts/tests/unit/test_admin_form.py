from django.test import TestCase

from apps.accounts.forms.admins import AdminCreateForm
from apps.accounts.tests.factories import PASSWORD, UserFactory
from apps.core.namespaces import RESERVED_NAMES
from apps.organizations.tests.factories import OrganizationFactory
from apps.repositories.tests.factories import RepositoryFactory

VALUES = {"username": "newadmin", "email": "newadmin@example.com", "password": PASSWORD}


class AdminCreateFormTests(TestCase):
    def submit(self, **overrides):
        data = VALUES | overrides
        return AdminCreateForm({"password_confirmation": data["password"], **data})

    def assert_refused(self, field, code, **overrides):
        form = self.submit(**overrides)
        self.assertFalse(form.is_valid())
        found = {name: [error.code for error in errors] for name, errors in form.errors.as_data().items()}
        self.assertEqual(found, {field: [code]})

    def test_form_has_only_the_fields_of_an_admin(self):
        self.assertEqual(list(AdminCreateForm().fields), ["username", "email", "password", "password_confirmation"])

    def test_only_the_expected_values_are_accepted(self):
        form = self.submit(username=" NewAdmin ", email="NewAdmin@Example.COM", role="SUPER_ADMIN", first_name="Ana")
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data, VALUES)

    def test_reserved_names_are_allowed(self):
        for username in RESERVED_NAMES:
            with self.subTest(username=username):
                form = self.submit(username=username)
                self.assertTrue(form.is_valid(), form.errors)

    def test_reserved_name_can_be_used_only_once(self):
        UserFactory(username="official", admin=True)
        self.assert_refused("username", "name_taken", username="official")

    def test_username_format(self):
        for username in ("abc", "a" * 31, "new-admin", "new admin"):
            with self.subTest(username=username):
                self.assert_refused("username", "invalid_name", username=username)

    def test_name_of_a_user_organization_or_official_repository_is_taken(self):
        UserFactory(username="bobby")
        OrganizationFactory(namespace="acme")
        RepositoryFactory(official=True, name="nginx")
        for username in ("bobby", "BOBBY", "acme", "nginx"):
            with self.subTest(username=username):
                self.assert_refused("username", "name_taken", username=username)

    def test_taken_email_is_refused_in_any_case(self):
        UserFactory(username="bobby", email="bobby@example.com")
        self.assert_refused("email", "email_taken", email="Bobby@Example.COM")

    def test_password_mismatch(self):
        self.assert_refused("password_confirmation", "password_mismatch", password_confirmation="An0ther-pass-word")

    def test_weak_passwords(self):
        cases = (
            ("password_too_short", "x7!kQ"),
            ("password_too_common", "password123"),
            ("password_entirely_numeric", "8305719264"),
            ("password_too_similar", "newadmin@example"),
        )
        for code, password in cases:
            with self.subTest(code=code):
                self.assert_refused("password", code, password=password)
