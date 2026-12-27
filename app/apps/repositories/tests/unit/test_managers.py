from django.test import TestCase

from apps.accounts.tests.factories import UserFactory
from apps.core.badges import Badge
from apps.organizations.tests.factories import MembershipFactory, OrganizationFactory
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


class RepositoryFilterTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = UserFactory(username="alice")
        cls.acme = MembershipFactory(user=cls.alice, organization__name="acme").organization
        cls.web = RepositoryFactory(owner_user=cls.alice, name="web")
        cls.web_private = RepositoryFactory(owner_user=cls.alice, name="my-web", private=True)
        cls.org_web = RepositoryFactory(owner_user=None, owner_org=cls.acme, name="web")
        cls.org_api = RepositoryFactory(owner_user=None, owner_org=cls.acme, name="api", private=True)
        cls.foreign = RepositoryFactory(name="web")
        cls.foreign_org = RepositoryFactory(owner_user=None, owner_org=OrganizationFactory(), name="web")
        cls.official = RepositoryFactory(official=True, name="web")

    def test_belonging_to_covers_the_user_and_the_organizations(self):
        expected = [self.web, self.web_private, self.org_web, self.org_api]
        self.assertCountEqual(Repository.objects.belonging_to(self.alice), expected)
        self.assertFalse(Repository.objects.belonging_to(UserFactory()).exists())

    def test_every_filter_combination(self):
        cases = (
            ({}, [self.web, self.web_private, self.org_web, self.org_api]),
            ({"q": "WEB"}, [self.web, self.web_private, self.org_web]),
            ({"owner": "alice"}, [self.web, self.web_private]),
            ({"owner": "acme"}, [self.org_web, self.org_api]),
            ({"visibility": "PRIVATE"}, [self.web_private, self.org_api]),
            ({"q": "web", "owner": "alice"}, [self.web, self.web_private]),
            ({"q": "web", "visibility": "PUBLIC"}, [self.web, self.org_web]),
            ({"owner": "acme", "visibility": "PRIVATE"}, [self.org_api]),
            ({"q": "web", "owner": "acme", "visibility": "PRIVATE"}, []),
        )
        for filters, expected in cases:
            with self.subTest(**filters):
                self.assertCountEqual(Repository.objects.belonging_to(self.alice).filtered(**filters), expected)
