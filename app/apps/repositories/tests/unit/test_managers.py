from django.test import TestCase

from apps.accounts.tests.factories import UserFactory
from apps.core.badges import Badge
from apps.repositories.models import Repository
from apps.repositories.tests.factories import RepositoryFactory, StarFactory


class RepositoryQuerySetTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.plain = RepositoryFactory()
        cls.hidden = RepositoryFactory(private=True)
        cls.official = RepositoryFactory(official=True)
        cls.verified = RepositoryFactory(owner_user=UserFactory(verified_publisher=True))
        cls.sponsored = RepositoryFactory(organization=True, owner_org__sponsored_oss=True)

    def test_public_and_official(self):
        self.assertNotIn(self.hidden, Repository.objects.public())
        self.assertEqual(Repository.objects.public().count(), 4)
        self.assertEqual(list(Repository.objects.official()), [self.official])

    def test_with_badge_matches_any_of_the_badges(self):
        cases = (
            ((Badge.OFFICIAL,), [self.official]),
            ((Badge.VERIFIED_PUBLISHER,), [self.verified]),
            (("SPONSORED_OSS",), [self.sponsored]),
            ((Badge.OFFICIAL, Badge.SPONSORED_OSS), [self.official, self.sponsored]),
        )
        for badges, expected in cases:
            with self.subTest(badges=badges):
                self.assertCountEqual(Repository.objects.with_badge(*badges), expected)
        self.assertEqual(Repository.objects.with_badge().count(), 5)

    def test_with_star_count(self):
        StarFactory(repository=self.plain)
        StarFactory(repository=self.plain)
        counts = {repo.pk: repo.star_count for repo in Repository.objects.with_star_count()}
        self.assertEqual((counts[self.plain.pk], counts[self.official.pk]), (2, 0))
