from datetime import timedelta
from unittest.mock import patch

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase

from apps.accounts.tests.factories import UserFactory
from apps.organizations.tests.factories import MembershipFactory, OrganizationFactory
from apps.registry.exceptions import RegistryError, RegistryUnavailable
from apps.registry.mock_client import MockRegistryClient
from apps.repositories import services
from apps.repositories.access import AccessLevel, get_access
from apps.repositories.enums import Visibility
from apps.repositories.models import Repository
from apps.repositories.tests.factories import RepositoryFactory, TagFactory


def make_older(repo):
    """Move the last update a day back: the clock of Windows can give two quick updates the same time."""
    updated_at = repo.updated_at - timedelta(days=1)
    Repository.objects.filter(pk=repo.pk).update(updated_at=updated_at)
    return updated_at


class CreateRepositoryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = UserFactory(username="alice")
        cls.bobby = UserFactory(username="bobby")
        cls.admin = UserFactory(admin=True)
        cls.super_admin = UserFactory(super_admin=True)
        cls.acme = OrganizationFactory(name="acme")
        MembershipFactory(user=cls.alice, organization=cls.acme)

    def create(self, **overrides):
        values = {
            "owner": self.alice,
            "name": "web",
            "description": "",
            "visibility": Visibility.PUBLIC,
            "creator": self.alice,
        }
        return services.create_repository(**(values | overrides))

    def assert_invalid(self, field, code, **overrides):
        count = Repository.objects.count()
        with self.assertRaises(ValidationError) as caught:
            self.create(**overrides)
        self.assertEqual([error.code for error in caught.exception.error_dict[field]], [code])
        self.assertEqual(Repository.objects.count(), count)

    def test_personal_repository(self):
        with self.assertLogs(services.logger, "INFO") as logs:
            repo = self.create(description="My site", visibility=Visibility.PRIVATE)
        repo.refresh_from_db()
        self.assertEqual((repo.owner_user, repo.owner_org, repo.is_official), (self.alice, None, False))
        self.assertEqual((repo.name, repo.description, repo.visibility), ("web", "My site", Visibility.PRIVATE))
        self.assertEqual(repo.created_by, self.alice)

        record = logs.records[0]
        self.assertEqual((record.levelname, record.getMessage()), ("INFO", "Repository created"))
        self.assertEqual((record.repo, record.visibility, record.owner), ("alice/web", "PRIVATE", "alice"))

    def test_any_member_creates_for_the_organization_and_manages_the_result(self):
        with self.assertLogs(services.logger, "INFO") as logs:
            repo = self.create(owner=self.acme, name="api", visibility=Visibility.PRIVATE)
        self.assertEqual((repo.owner_user, repo.owner_org, repo.is_official), (None, self.acme, False))
        self.assertIs(get_access(self.alice, repo), AccessLevel.ADMIN)
        self.assertEqual((logs.records[0].repo, logs.records[0].owner), ("acme/api", "acme"))

    def test_admins_create_official_repositories(self):
        for creator, name in ((self.admin, "nginx"), (self.super_admin, "redis")):
            with self.subTest(creator=creator.role):
                with self.assertLogs(services.logger, "INFO") as logs:
                    repo = self.create(owner=None, name=name, creator=creator)
                self.assertTrue(repo.is_official)
                self.assertEqual((repo.owner_user, repo.owner_org, repo.created_by), (None, None, creator))
                self.assertEqual((logs.records[0].repo, logs.records[0].owner), (name, "official"))

    def test_creator_must_be_allowed_to_create_for_the_owner(self):
        cases = (
            ("official by a regular user", None, self.alice, "official"),
            ("personal repository of an admin", self.admin, self.admin, self.admin.username),
            ("repository of somebody else", self.alice, self.bobby, "alice"),
            ("organization without membership", self.acme, self.bobby, "acme"),
            ("organization by an admin", self.acme, self.admin, "acme"),
        )
        for label, owner, creator, logged_owner in cases:
            with self.subTest(label):
                with self.assertLogs(services.logger, "WARNING") as logs, self.assertRaises(PermissionDenied):
                    self.create(owner=owner, creator=creator)
                self.assertEqual(logs.records[0].getMessage(), "Repository creation denied")
                self.assertEqual((logs.records[0].user, logs.records[0].owner), (creator.username, logged_owner))
        self.assertFalse(Repository.objects.exists())

    def test_invalid_values(self):
        cases = (
            ("name", "invalid_repository_name", {"name": "My Repo"}),
            ("name", "invalid_repository_name", {"name": "a"}),
            ("name", "invalid_repository_name", {"name": "web-"}),
            ("name", "blank", {"name": ""}),
            ("description", "max_length", {"description": "x" * 101}),
            ("visibility", "invalid_choice", {"visibility": "SECRET"}),
        )
        for field, code, overrides in cases:
            with self.subTest(**overrides):
                self.assert_invalid(field, code, **overrides)

    def test_name_is_unique_per_owner(self):
        self.create()
        self.create(owner=self.acme)
        self.assert_invalid("name", "name_taken")
        self.assert_invalid("name", "name_taken", owner=self.acme)

    def test_same_name_is_free_under_another_owner(self):
        RepositoryFactory(owner_user=self.bobby, name="web")
        RepositoryFactory(official=True, name="web")
        self.create()
        self.create(owner=self.acme)
        self.assertEqual(Repository.objects.filter(name="web").count(), 4)

    def test_official_name_lives_in_the_global_name_space(self):
        RepositoryFactory(official=True, name="nginx")
        for name, code in (
            ("alice", "name_taken"),
            ("acme", "name_taken"),
            ("nginx", "name_taken"),
            ("library", "reserved_name"),
        ):
            with self.subTest(name=name):
                self.assert_invalid("name", code, owner=None, name=name, creator=self.admin)

    def test_name_taken_between_the_check_and_the_save(self):
        self.create()
        with patch.object(services, "_require_free_name"):
            self.assert_invalid("name", "name_taken")


class UpdateRepositoryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.repo = RepositoryFactory(owner_user__username="alice", name="web", description="Old")

    def test_saves_logs_and_touches_the_last_update(self):
        before = make_older(self.repo)
        with self.assertLogs(services.logger, "INFO") as logs:
            result = services.update_repository(self.repo, description="New", visibility=Visibility.PRIVATE)
        repo = Repository.objects.get(pk=self.repo.pk)
        self.assertEqual(result, repo)
        self.assertEqual((repo.name, repo.description, repo.visibility), ("web", "New", Visibility.PRIVATE))
        self.assertGreater(repo.updated_at, before)

        record = logs.records[0]
        self.assertEqual((record.levelname, record.getMessage()), ("INFO", "Repository updated"))
        self.assertEqual((record.repo, record.visibility), ("alice/web", "PRIVATE"))

    def test_invalid_values_are_not_saved(self):
        for field, value in (("description", "x" * 101), ("visibility", "SECRET")):
            with self.subTest(field=field):
                values = {"description": "New", "visibility": Visibility.PUBLIC} | {field: value}
                with self.assertRaises(ValidationError) as caught:
                    services.update_repository(self.repo, **values)
                self.assertEqual(list(caught.exception.error_dict), [field])
                repo = Repository.objects.get(pk=self.repo.pk)
                self.assertEqual((repo.description, repo.visibility), ("Old", Visibility.PUBLIC))


class DeleteTagTests(TestCase):
    def setUp(self):
        self.registry = MockRegistryClient()
        patcher = patch.object(services, "get_registry_client", return_value=self.registry)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.repo = RepositoryFactory(owner_user__username="alice", name="web")
        self.before = make_older(self.repo)

    def add(self, name, digest, repo=None):
        repo = repo or self.repo
        self.registry.push(repo.registry_path, name, digest=digest)
        return TagFactory(repository=repo, name=name, digest=digest)

    def names(self, repo=None):
        return sorted((repo or self.repo).tags.values_list("name", flat=True))

    def test_only_tag_of_its_image(self):
        tag = self.add("v1", "sha256:one")
        self.add("v2", "sha256:two")
        with self.assertLogs(services.logger, "INFO") as logs:
            services.delete_tag(tag)
        self.assertEqual(self.names(), ["v2"])
        self.assertEqual(self.registry.calls, [("delete_tag", "alice/web", "v1")])
        self.assertGreater(Repository.objects.get(pk=self.repo.pk).updated_at, self.before)

        record = logs.records[0]
        self.assertEqual((record.levelname, record.getMessage()), ("INFO", "Tag deleted"))
        self.assertEqual((record.repo, record.tag, record.digest), ("alice/web", "v1", "sha256:one"))

    def test_other_tags_of_the_image_stay(self):
        other = RepositoryFactory()
        self.add("latest", "sha256:one", other)
        tag = self.add("latest", "sha256:one")
        self.add("v1", "sha256:one")
        services.delete_tag(tag)
        self.assertEqual((self.names(), self.names(other)), (["v1"], ["latest"]))
        self.assertEqual(self.registry.list_tags("alice/web"), ["v1"])
        self.assertEqual(self.registry.list_tags(other.registry_path), ["latest"])

    def test_registry_failure_changes_nothing(self):
        tag = self.add("v1", "sha256:one")
        for error in (RegistryUnavailable("down"), RegistryError("refused")):
            with self.subTest(error=type(error).__name__):
                with (
                    patch.object(self.registry, "delete_tag", side_effect=error),
                    self.assertLogs(services.logger, "ERROR") as logs,
                    self.assertRaises(type(error)),
                ):
                    services.delete_tag(tag)
                self.assertEqual((logs.records[0].getMessage(), logs.records[0].tag), ("Tag deletion failed", "v1"))
                self.assertEqual(self.names(), ["v1"])
                self.assertEqual(Repository.objects.get(pk=self.repo.pk).updated_at, self.before)
