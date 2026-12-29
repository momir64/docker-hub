from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.test import TestCase

from apps.accounts.tests.factories import UserFactory
from apps.organizations import permissions
from apps.organizations.tests.factories import MembershipFactory, OrganizationFactory


class RequireAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.organization = OrganizationFactory(namespace="acme", name="Acme Corporation")
        cls.owner = cls.organization.owner
        cls.member = MembershipFactory(organization=cls.organization).user
        # The owner of another organization has no rights here.
        cls.stranger = OrganizationFactory().owner

    def assert_denied(self, check, user, error):
        with self.assertLogs(permissions.logger, "WARNING") as logs, self.assertRaises(error):
            check(user, self.organization, "settings")
        self.assertEqual(len(logs.records), 1)
        record = logs.records[0]
        self.assertEqual(
            (record.levelname, record.getMessage(), record.user, record.org, record.action),
            ("WARNING", "Denied action", user.username, "acme", "settings"),
        )

    def test_allowed_users_pass_without_a_log_line(self):
        with self.assertNoLogs(permissions.logger, "WARNING"):
            permissions.require_member(self.owner, self.organization, "detail")
            permissions.require_member(self.member, self.organization, "detail")
            permissions.require_owner(self.owner, self.organization, "settings")

    def test_member_is_not_the_owner(self):
        self.assert_denied(permissions.require_owner, self.member, PermissionDenied)

    def test_strangers_and_admins_do_not_learn_that_the_organization_exists(self):
        for user in (self.stranger, UserFactory(admin=True), UserFactory(super_admin=True)):
            for check in (permissions.require_member, permissions.require_owner):
                with self.subTest(role=user.role, check=check.__name__):
                    self.assert_denied(check, user, Http404)
