from datetime import UTC, datetime, timedelta

from django.test import TestCase

from apps.accounts.tests.factories import UserFactory
from apps.core.badges import Badge
from apps.organizations.tests.factories import MembershipFactory, OrganizationFactory
from apps.repositories.models import Repository
from apps.repositories.tests.factories import RepositoryFactory, StarFactory, TagFactory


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

    def test_starred_by_keeps_the_count_of_all_users(self):
        star = StarFactory(repository=self.plain)
        StarFactory(repository=self.plain)
        StarFactory(repository=self.official)
        repos = Repository.objects.starred_by(star.user).with_star_count()
        self.assertEqual([(repo, repo.star_count) for repo in repos], [(self.plain, 2)])


class RepositoryFilterTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = UserFactory(username="alice")
        cls.acme = MembershipFactory(user=cls.alice, organization__namespace="acme").organization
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


class TagQuerySetTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.repo = RepositoryFactory()
        now = datetime(2026, 12, 27, 10, 30, tzinfo=UTC)
        # "v1" and "V1-slim" are equal in time and size, so the last field of the order decides.
        for name, size, age in (("v2", 3000, 2), ("v1", 2000, 1), ("V1-slim", 2000, 1), ("latest", 1000, 0)):
            TagFactory(repository=cls.repo, name=name, size_bytes=size, pushed_at=now - timedelta(days=age))

    def names(self, tags):
        return [tag.name for tag in tags]

    def test_filtered(self):
        cases = (("", ["V1-slim", "latest", "v1", "v2"]), ("V1", ["V1-slim", "v1"]), ("test", ["latest"]), ("x", []))
        for q, expected in cases:
            with self.subTest(q=q):
                self.assertCountEqual(self.names(self.repo.tags.filtered(q=q)), expected)
        self.assertEqual(self.repo.tags.filtered().count(), 4)

    def test_sorted_by(self):
        cases = (
            ("newest", ["latest", "V1-slim", "v1", "v2"]),
            ("oldest", ["v2", "v1", "V1-slim", "latest"]),
        )
        for sort, expected in cases:
            with self.subTest(sort=sort):
                self.assertEqual(self.names(self.repo.tags.sorted_by(sort)), expected)
        self.assertEqual(self.names(self.repo.tags.sorted_by()), cases[0][1])

    def test_sorted_by_name_and_size(self):
        # Upper and lower case sort differently in SQLite and PostgreSQL.
        tags = self.repo.tags.exclude(name="V1-slim")
        self.assertEqual(self.names(tags.sorted_by("name")), ["latest", "v1", "v2"])
        self.assertEqual(self.names(tags.sorted_by("size")), ["v2", "v1", "latest"])
        TagFactory(repository=self.repo, name="a", size_bytes=2000)
        self.assertEqual(self.names(tags.sorted_by("size")), ["v2", "a", "v1", "latest"])

    def test_filter_and_sort_together(self):
        self.assertEqual(self.names(self.repo.tags.filtered(q="v").sorted_by("oldest")), ["v2", "v1", "V1-slim"])
