from django.test import TestCase

from apps.accounts.tests.factories import UserFactory
from apps.core.badges import Badge, badges_for
from apps.organizations.tests.factories import OrganizationFactory
from apps.repositories.tests.factories import RepositoryFactory


class BadgesForTests(TestCase):
    def test_user_and_organization_flags(self):
        self.assertEqual(badges_for(UserFactory()), [])
        self.assertEqual(badges_for(UserFactory(verified_publisher=True)), [Badge.VERIFIED_PUBLISHER])
        self.assertEqual(
            badges_for(OrganizationFactory(verified_publisher=True, sponsored_oss=True)),
            [Badge.VERIFIED_PUBLISHER, Badge.SPONSORED_OSS],
        )

    def test_repository_shows_the_flags_of_its_owner(self):
        personal = RepositoryFactory(owner_user=UserFactory(sponsored_oss=True))
        owned = RepositoryFactory(organization=True, owner_org__verified_publisher=True)
        self.assertEqual(badges_for(personal), [Badge.SPONSORED_OSS])
        self.assertEqual(badges_for(owned), [Badge.VERIFIED_PUBLISHER])
        self.assertEqual(badges_for(RepositoryFactory()), [])

    def test_official_repository_shows_only_the_official_badge(self):
        self.assertEqual(badges_for(RepositoryFactory(official=True)), [Badge.OFFICIAL])
