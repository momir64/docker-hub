from unittest.mock import patch

from django.test import TestCase

from apps.accounts import badges
from apps.accounts.badges import set_badge
from apps.accounts.tests.factories import UserFactory
from apps.core.badges import Badge
from apps.organizations.tests.factories import OrganizationFactory
from apps.repositories.tests.factories import RepositoryFactory


class SetBadgeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.actor = UserFactory(username="boss", admin=True)
        cls.user = UserFactory(username="alice")
        cls.organization = OrganizationFactory(namespace="acme")

    def setUp(self):
        patcher = patch("apps.accounts.badges.bump_version")
        self.bump_version = patcher.start()
        self.addCleanup(patcher.stop)

    def flags(self, target):
        target.refresh_from_db()
        return target.verified_publisher, target.sponsored_oss

    def test_each_badge_is_switched_on_and_off_on_its_own(self):
        steps = (
            (Badge.VERIFIED_PUBLISHER, True, (True, False)),
            (Badge.SPONSORED_OSS, True, (True, True)),
            (Badge.VERIFIED_PUBLISHER, False, (False, True)),
            (Badge.SPONSORED_OSS, False, (False, False)),
        )
        for target in (self.user, self.organization):
            for badge, enabled, expected in steps:
                with self.subTest(target=target, badge=badge, enabled=enabled):
                    set_badge(target, badge, enabled, self.actor)
                    self.assertEqual(self.flags(target), expected)

    def test_change_is_logged_and_clears_the_explore_cache(self):
        for target, name in ((self.user, "alice"), (self.organization, "acme")):
            with self.subTest(target=name):
                self.bump_version.reset_mock()
                with self.assertLogs(badges.logger, "INFO") as logs:
                    set_badge(target, Badge.SPONSORED_OSS, True, self.actor)
                found = [(r.levelname, r.getMessage(), r.target, r.badge, r.enabled, r.actor) for r in logs.records]
                self.assertEqual(found, [("INFO", "Badge changed", name, "SPONSORED_OSS", True, "boss")])
                self.bump_version.assert_called_once_with("explore")

    def test_same_value_again_changes_and_logs_nothing(self):
        for target in (self.user, self.organization):
            for enabled in (True, False):
                with self.subTest(target=target, enabled=enabled):
                    set_badge(target, Badge.VERIFIED_PUBLISHER, enabled, self.actor)
                    self.bump_version.reset_mock()
                    with self.assertNoLogs(badges.logger, "INFO"), self.assertNumQueries(0):
                        set_badge(target, Badge.VERIFIED_PUBLISHER, enabled, self.actor)
                    self.bump_version.assert_not_called()
                    self.assertEqual(self.flags(target), (enabled, False))

    def test_only_the_flag_is_saved(self):
        self.user.bio = "Not saved"
        set_badge(self.user, Badge.VERIFIED_PUBLISHER, True, self.actor)
        self.user.refresh_from_db()
        self.assertEqual(self.user.bio, "")

    def test_wrong_target_or_badge_is_rejected(self):
        cases = (
            (UserFactory(admin=True), Badge.VERIFIED_PUBLISHER),
            (UserFactory(super_admin=True), Badge.VERIFIED_PUBLISHER),
            (RepositoryFactory(), Badge.VERIFIED_PUBLISHER),
            (None, Badge.VERIFIED_PUBLISHER),
            (self.user, Badge.OFFICIAL),
            (self.organization, Badge.OFFICIAL),
            (self.user, "GOLD"),
        )
        for target, badge in cases:
            with self.subTest(target=target, badge=badge):
                with self.assertNoLogs(badges.logger, "INFO"), self.assertRaises(ValueError):
                    set_badge(target, badge, True, self.actor)
        self.bump_version.assert_not_called()
        self.assertEqual(self.flags(self.user), (False, False))
