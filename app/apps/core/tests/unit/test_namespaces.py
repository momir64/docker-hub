from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase

from apps.accounts.tests.factories import UserFactory
from apps.core.namespaces import (
    RESERVED_NAMES,
    is_name_taken,
    validate_namespace_name,
    validate_repository_name,
)
from apps.organizations.tests.factories import OrganizationFactory
from apps.repositories.tests.factories import RepositoryFactory


class NamespaceValidatorTests(SimpleTestCase):
    def test_namespace_names(self):
        for value in ("abcd", "a1b2", "x" * 30):
            with self.subTest(value=value):
                validate_namespace_name(value)
        for value in ("abc", "x" * 31, "Abcd", "ab-cd", "ab cd", "abcd\n", ""):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                validate_namespace_name(value)

    def test_reserved_names_need_permission(self):
        for value in RESERVED_NAMES:
            with self.subTest(value=value):
                if len(value) >= 4:
                    with self.assertRaises(ValidationError):
                        validate_namespace_name(value)
                    validate_namespace_name(value, allow_reserved=True)

    def test_repository_names(self):
        for value in ("ab", "web-app", "web.app", "web_app", "a1", "x" * 100):
            with self.subTest(value=value):
                validate_repository_name(value)
        for value in ("a", "x" * 101, "-web", "web-", "web--app", "Web", "web app", "web/app"):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                validate_repository_name(value)


class NameTakenTests(TestCase):
    def test_users_organizations_and_official_repositories_share_one_name_space(self):
        UserFactory(username="alice")
        OrganizationFactory(namespace="acme", name="Rockets")
        RepositoryFactory(name="nginx", official=True)
        for value in ("alice", "ALICE", "acme", "nginx"):
            with self.subTest(value=value):
                self.assertTrue(is_name_taken(value))

    def test_the_shown_name_of_an_organization_takes_nothing(self):
        OrganizationFactory(namespace="acme", name="rockets")
        self.assertFalse(is_name_taken("rockets"))

    def test_other_repositories_do_not_take_a_name(self):
        RepositoryFactory(name="webapp")
        self.assertFalse(is_name_taken("webapp"))
