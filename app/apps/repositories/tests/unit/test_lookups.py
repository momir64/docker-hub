from django.http import Http404
from django.test import TestCase

from apps.organizations.tests.factories import OrganizationFactory
from apps.repositories.lookups import get_repository
from apps.repositories.tests.factories import RepositoryFactory


class GetRepositoryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.personal = RepositoryFactory(owner_user__username="alice", name="web")
        cls.organization = RepositoryFactory(
            owner_user=None, owner_org=OrganizationFactory(namespace="acme"), name="web"
        )
        cls.official = RepositoryFactory(official=True, name="web")

    def test_owner_decides_between_repositories_with_the_same_name(self):
        for owner, repo in (("alice", self.personal), ("acme", self.organization), (None, self.official)):
            with self.subTest(owner=owner):
                self.assertEqual(get_repository(owner=owner, name="web"), repo)

    def test_unknown_owner_or_name(self):
        for owner, name in (("alice", "we"), ("bobby", "web"), (None, "nginx")):
            with self.subTest(owner=owner, name=name), self.assertRaises(Http404):
                get_repository(owner=owner, name=name)

    def test_owner_is_loaded_with_the_repository(self):
        with self.assertNumQueries(1):
            self.assertEqual(get_repository(owner="acme", name="web").registry_path, "acme/web")
