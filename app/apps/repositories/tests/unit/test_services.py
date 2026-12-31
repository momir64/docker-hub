from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase

from apps.accounts.tests.factories import UserFactory
from apps.organizations.tests.factories import MembershipFactory, OrganizationFactory
from apps.registry.exceptions import RegistryError, RegistryUnavailable
from apps.registry.mock_client import MockRegistryClient
from apps.repositories import services
from apps.repositories.access import AccessLevel, get_access
from apps.repositories.enums import Visibility
from apps.repositories.models import Repository, Star, Tag, TeamRepositoryPermission
from apps.repositories.tests.factories import (
    RepositoryFactory,
    StarFactory,
    TagFactory,
    TeamRepositoryPermissionFactory,
)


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
        cls.acme = OrganizationFactory(namespace="acme")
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


class RegistryTestCase(TestCase):
    def setUp(self):
        self.registry = MockRegistryClient()
        patcher = patch.object(services, "get_registry_client", return_value=self.registry)
        patcher.start()
        self.addCleanup(patcher.stop)


class DeleteRepositoryTests(RegistryTestCase):
    def setUp(self):
        super().setUp()
        self.repo = RepositoryFactory(owner_user__username="alice", name="web")

    def deleted_digests(self):
        return [call[2] for call in self.registry.calls if call[0] == "delete_manifest"]

    def assert_fails(self, error):
        with self.assertLogs(services.logger, "ERROR") as logs, self.assertRaises(error):
            services.delete_repository(self.repo)
        record = logs.records[0]
        self.assertEqual((record.getMessage(), record.repo), ("Repository deletion failed", "alice/web"))
        self.assertTrue(Repository.objects.filter(pk=self.repo.pk).exists())

    def test_never_pushed_repository_skips_the_registry_part(self):
        with self.assertLogs(services.logger, "INFO") as logs:
            services.delete_repository(self.repo)
        self.assertFalse(Repository.objects.exists())
        self.assertEqual(self.registry.calls, [("list_tags", "alice/web")])
        record = logs.records[0]
        self.assertEqual((record.levelname, record.getMessage()), ("INFO", "Repository deleted"))
        self.assertEqual((record.repo, record.manifests), ("alice/web", 0))

    def test_shared_digests_are_deleted_once_and_other_repositories_stay(self):
        other = RepositoryFactory(owner_user__username="bobby", name="web")
        for path, tag, digest in (
            ("alice/web", "latest", "sha256:two"),
            ("alice/web", "v1", "sha256:one"),
            ("alice/web", "v2", "sha256:two"),
            ("bobby/web", "v1", "sha256:one"),
        ):
            self.registry.push(path, tag, digest=digest)
        with self.assertLogs(services.logger, "INFO") as logs:
            services.delete_repository(self.repo)
        self.assertEqual(self.deleted_digests(), ["sha256:one", "sha256:two"])
        self.assertEqual(logs.records[0].manifests, 2)
        self.assertEqual((self.registry.list_tags("alice/web"), self.registry.list_tags("bobby/web")), ([], ["v1"]))
        self.assertEqual(list(Repository.objects.all()), [other])

    def test_tags_are_read_from_the_registry_and_not_from_the_database(self):
        TagFactory(repository=self.repo, name="old", digest="sha256:old")
        self.registry.push("alice/web", "new", digest="sha256:new")
        services.delete_repository(self.repo)
        self.assertEqual(self.deleted_digests(), ["sha256:new"])

    def test_rows_that_belong_to_the_repository_go_with_it(self):
        repo = TeamRepositoryPermissionFactory().repository
        TagFactory(repository=repo)
        StarFactory(repository=repo)
        kept = StarFactory(repository=self.repo)
        services.delete_repository(repo)
        self.assertEqual(list(Star.objects.all()), [kept])
        self.assertFalse(Tag.objects.exists() or TeamRepositoryPermission.objects.exists())

    def test_tag_that_disappears_after_the_listing_is_skipped(self):
        self.registry.push("alice/web", "v1", digest="sha256:one")
        with patch.object(self.registry, "list_tags", return_value=["gone", "v1"]):
            services.delete_repository(self.repo)
        self.assertEqual(self.deleted_digests(), ["sha256:one"])
        self.assertFalse(Repository.objects.exists())

    def test_registry_down_or_refusing_changes_nothing(self):
        self.registry.push("alice/web", "v1")
        TagFactory(repository=self.repo, name="v1")
        for method in ("list_tags", "get_tag_info", "delete_manifest"):
            for error in (RegistryUnavailable("down"), RegistryError("refused")):
                with self.subTest(method=method, error=type(error).__name__):
                    with patch.object(self.registry, method, side_effect=error):
                        self.assert_fails(type(error))
                    self.assertEqual(self.repo.tags.count(), 1)
        self.assertEqual(self.registry.list_tags("alice/web"), ["v1"])

    def test_next_attempt_continues_after_a_failure_in_the_middle(self):
        for tag, digest in (("v1", "sha256:one"), ("v2", "sha256:two")):
            self.registry.push("alice/web", tag, digest=digest)
        delete_manifest = self.registry.delete_manifest

        def fail_on_the_second(path, digest):
            if digest == "sha256:two":
                raise RegistryUnavailable("down")
            delete_manifest(path, digest)

        with patch.object(self.registry, "delete_manifest", side_effect=fail_on_the_second):
            self.assert_fails(RegistryUnavailable)
        self.assertEqual(self.registry.list_tags("alice/web"), ["v2"])

        with self.assertLogs(services.logger, "INFO") as logs:
            services.delete_repository(self.repo)
        self.assertEqual(logs.records[0].manifests, 1)
        self.assertEqual(self.registry.list_tags("alice/web"), [])
        self.assertFalse(Repository.objects.exists())


class DeleteTagTests(RegistryTestCase):
    def setUp(self):
        super().setUp()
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


class StarTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = UserFactory(username="alice")
        cls.bobby = UserFactory(username="bobby")
        cls.acme = MembershipFactory(user=cls.alice, organization__namespace="acme").organization
        cls.foreign = RepositoryFactory(owner_user=cls.bobby, name="web")
        cls.foreign_org = RepositoryFactory(organization=True)
        cls.official = RepositoryFactory(official=True, name="nginx")
        cls.org_repo = RepositoryFactory(owner_user=None, owner_org=cls.acme, name="api")

    def star_count(self, repo):
        return Repository.objects.with_star_count().get(pk=repo.pk).star_count

    def test_public_repositories_of_others_are_starred_and_unstarred(self):
        for repo in (self.foreign, self.foreign_org, self.official):
            for starred, message in ((True, "Repository starred"), (False, "Repository unstarred")):
                with self.subTest(repo=repo.registry_path, starred=starred):
                    self.assertTrue(services.can_star(self.alice, repo))
                    with self.assertLogs(services.logger, "INFO") as logs:
                        self.assertIs(services.toggle_star(self.alice, repo), starred)
                    self.assertEqual(self.star_count(repo), int(starred))
                    record = logs.records[0]
                    self.assertEqual((record.levelname, record.getMessage()), ("INFO", message))
                    self.assertEqual((record.user, record.repo), ("alice", repo.registry_path))

    def test_star_is_denied(self):
        cases = (
            ("own repository", self.bobby, self.foreign),
            ("repository of an own organization", self.alice, self.org_repo),
            ("repository of an owned organization", self.acme.owner, self.org_repo),
            ("private repository", self.alice, RepositoryFactory(private=True)),
            ("private official repository", self.alice, RepositoryFactory(official=True, private=True)),
            ("admin", UserFactory(admin=True), self.foreign),
            ("super admin", UserFactory(super_admin=True), self.official),
        )
        for label, user, repo in cases:
            with self.subTest(label):
                self.assertFalse(services.can_star(user, repo))
                with self.assertLogs(services.logger, "WARNING") as logs, self.assertRaises(PermissionDenied):
                    services.toggle_star(user, repo)
                self.assertEqual(logs.records[0].getMessage(), "Repository star denied")
                self.assertEqual((logs.records[0].user, logs.records[0].repo), (user.username, repo.registry_path))
        self.assertFalse(Star.objects.exists())

    def test_anonymous_visitor_cannot_star(self):
        self.assertFalse(services.can_star(AnonymousUser(), self.foreign))

    def test_count_is_the_number_of_users(self):
        for user in (self.alice, UserFactory(), UserFactory()):
            services.toggle_star(user, self.foreign)
        self.assertEqual(self.star_count(self.foreign), 3)
        services.toggle_star(self.alice, self.foreign)
        self.assertEqual(self.star_count(self.foreign), 2)

    def test_star_given_before_the_rules_changed_can_be_removed(self):
        StarFactory(user=self.alice, repository=self.org_repo)
        self.assertIs(services.toggle_star(self.alice, self.org_repo), False)
        self.assertFalse(Star.objects.exists())

    def test_new_member_loses_only_the_stars_of_the_organization(self):
        dylan = UserFactory(username="dylan")
        StarFactory(user=dylan, repository=self.org_repo)
        kept = [
            StarFactory(user=dylan, repository=self.foreign),
            StarFactory(user=dylan, repository=self.foreign_org),
            StarFactory(user=self.bobby, repository=self.org_repo),
        ]
        with self.assertLogs(services.logger, "INFO") as logs:
            services.remove_organization_stars(dylan, self.acme)
        self.assertCountEqual(Star.objects.all(), kept)
        record = logs.records[0]
        self.assertEqual(record.getMessage(), "Stars of a new member removed")
        self.assertEqual((record.user, record.org, record.stars), ("dylan", "acme", 1))
        with self.assertNoLogs(services.logger):
            services.remove_organization_stars(dylan, self.acme)
