from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.accounts.tests.factories import UserFactory
from apps.organizations.tests.factories import OrganizationFactory, TeamFactory
from apps.repositories.enums import AccessLevel
from apps.repositories.models import Repository, Star, Tag, TeamRepositoryPermission
from apps.repositories.tests.factories import (
    RepositoryFactory,
    StarFactory,
    TagFactory,
    TeamRepositoryPermissionFactory,
)


class RepositoryModelTests(TestCase):
    def assert_rejected(self, create):
        with self.assertRaises(IntegrityError), transaction.atomic():
            create()

    def test_exactly_one_kind_of_owner(self):
        user = UserFactory()
        organization = OrganizationFactory()
        cases = {
            "two owners": {"owner_user": user, "owner_org": organization},
            "no owner": {},
            "official with a user": {"owner_user": user, "is_official": True},
            "official with an organization": {"owner_org": organization, "is_official": True},
        }
        for label, fields in cases.items():
            with self.subTest(label):
                self.assert_rejected(lambda: Repository.objects.create(name="web", **fields))

    def test_name_is_unique_per_owner(self):
        personal = RepositoryFactory(name="web")
        owned = RepositoryFactory(name="web", organization=True)
        RepositoryFactory(name="web", official=True)
        RepositoryFactory(name="web")
        self.assert_rejected(lambda: RepositoryFactory(name="web", owner_user=personal.owner_user))
        self.assert_rejected(lambda: RepositoryFactory(name="web", owner_user=None, owner_org=owned.owner_org))
        self.assert_rejected(lambda: RepositoryFactory(name="web", official=True))

    def test_registry_path_and_url(self):
        personal = RepositoryFactory(name="web", owner_user=UserFactory(username="alice"))
        owned = RepositoryFactory(name="api", owner_user=None, owner_org=OrganizationFactory(namespace="acme"))
        official = RepositoryFactory(name="nginx", official=True)
        self.assertEqual(
            [(repo.registry_path, repo.get_absolute_url()) for repo in (personal, owned, official)],
            [("alice/web", "/r/alice/web/"), ("acme/api", "/r/acme/api/"), ("nginx", "/_/nginx/")],
        )

    def test_tag_name_is_unique_and_digests_are_shared(self):
        tag = TagFactory(name="v1")
        TagFactory(name="latest", repository=tag.repository, digest=tag.digest)
        self.assert_rejected(lambda: TagFactory(name="v1", repository=tag.repository))

    def test_star_is_unique(self):
        star = StarFactory()
        self.assert_rejected(lambda: Star.objects.create(user=star.user, repository=star.repository))

    def test_team_permission_is_unique_and_stores_real_levels_only(self):
        permission = TeamRepositoryPermissionFactory()
        self.assertEqual(permission.repository.owner_org, permission.team.organization)
        self.assert_rejected(
            lambda: TeamRepositoryPermission.objects.create(
                team=permission.team, repository=permission.repository, access=AccessLevel.WRITE
            )
        )
        self.assert_rejected(
            lambda: TeamRepositoryPermission.objects.create(
                team=TeamFactory(organization=permission.team.organization),
                repository=permission.repository,
                access=AccessLevel.NONE,
            )
        )

    def test_deleting_a_repository_removes_its_rows(self):
        tag = TagFactory()
        StarFactory(repository=tag.repository)
        tag.repository.delete()
        self.assertFalse(Tag.objects.exists() or Star.objects.exists())
