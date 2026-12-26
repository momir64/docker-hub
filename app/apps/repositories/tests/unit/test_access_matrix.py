from unittest.mock import patch

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.test import TestCase

from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.organizations.tests.factories import (
    MembershipFactory,
    OrganizationFactory,
    TeamFactory,
    TeamMembershipFactory,
)
from apps.repositories import access
from apps.repositories.access import AccessLevel, get_access, visible_to
from apps.repositories.enums import Visibility
from apps.repositories.models import Repository
from apps.repositories.tests.factories import RepositoryFactory, TeamRepositoryPermissionFactory

NONE, READ, WRITE, ADMIN = AccessLevel

REPOSITORIES = (
    "personal_public",
    "personal_private",
    "org_public",
    "org_private",
    "official_public",
    "official_private",
)

# One row per actor, one column per entry of REPOSITORIES.
MATRIX = {
    "anonymous": (READ, NONE, READ, NONE, READ, NONE),
    "inactive_owner": (READ, NONE, READ, NONE, READ, NONE),
    "stranger": (READ, NONE, READ, NONE, READ, NONE),
    "personal_owner": (ADMIN, ADMIN, READ, NONE, READ, NONE),
    "org_owner": (READ, NONE, ADMIN, ADMIN, READ, NONE),
    "member": (READ, NONE, READ, NONE, READ, NONE),
    "team_reader": (READ, NONE, READ, READ, READ, NONE),
    "team_writer": (READ, NONE, WRITE, WRITE, READ, NONE),
    "team_admin": (READ, NONE, ADMIN, ADMIN, READ, NONE),
    "creator": (READ, NONE, ADMIN, ADMIN, READ, NONE),
    "admin": (READ, NONE, READ, NONE, ADMIN, ADMIN),
    "super_admin": (READ, NONE, READ, NONE, ADMIN, ADMIN),
}


class AccessTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        personal_owner = UserFactory()
        cls.org = OrganizationFactory()
        creator = MembershipFactory(organization=cls.org).user
        cls.repos = {}
        for visibility in Visibility:
            suffix = visibility.lower()
            cls.repos[f"personal_{suffix}"] = RepositoryFactory(owner_user=personal_owner, visibility=visibility)
            cls.repos[f"org_{suffix}"] = RepositoryFactory(
                owner_user=None, owner_org=cls.org, created_by=creator, visibility=visibility
            )
            cls.repos[f"official_{suffix}"] = RepositoryFactory(official=True, visibility=visibility)

        inactive_owner = User.objects.get(pk=personal_owner.pk)
        inactive_owner.is_active = False
        cls.actors = {
            "anonymous": AnonymousUser(),
            "inactive_owner": inactive_owner,
            "stranger": UserFactory(),
            "personal_owner": personal_owner,
            "org_owner": cls.org.owner,
            "member": MembershipFactory(organization=cls.org).user,
            "team_reader": cls.grant(READ),
            "team_writer": cls.grant(WRITE),
            "team_admin": cls.grant(ADMIN),
            "creator": creator,
            "admin": UserFactory(admin=True),
            "super_admin": UserFactory(super_admin=True),
        }

    @classmethod
    def grant(cls, level, user=None):
        """Put the user in a new team that has the level on both organization repositories."""
        team = TeamFactory(organization=cls.org)
        for name in ("org_public", "org_private"):
            TeamRepositoryPermissionFactory(team=team, repository=cls.repos[name], access=level)
        return TeamMembershipFactory(team=team, user=user or UserFactory()).user

    def assert_visible_matches_access(self):
        for actor, user in self.actors.items():
            visible = list(visible_to(user))
            self.assertEqual(len(visible), len(set(visible)), actor)
            for repo in Repository.objects.select_related("owner_org"):
                with self.subTest(actor=actor, repo=repo.registry_path, visibility=repo.visibility):
                    self.assertEqual(repo in visible, get_access(user, repo) >= READ)


class AccessMatrixTests(AccessTestCase):
    def test_every_cell_of_the_matrix(self):
        self.assertEqual(MATRIX.keys(), self.actors.keys())
        for actor, row in MATRIX.items():
            for name, expected in zip(REPOSITORIES, row, strict=True):
                with self.subTest(actor=actor, repo=name):
                    result = get_access(self.actors[actor], self.repos[name])
                    self.assertIs(result, expected)

    def test_visible_to_returns_exactly_the_readable_repositories(self):
        for actor, row in MATRIX.items():
            with self.subTest(actor=actor):
                expected = [self.repos[name] for name, level in zip(REPOSITORIES, row, strict=True) if level >= READ]
                self.assertCountEqual(visible_to(self.actors[actor]), expected)
        self.assert_visible_matches_access()

    def test_helpers_follow_the_level(self):
        repo = self.repos["org_private"]
        cases = (
            ("member", (False, False, False)),
            ("team_reader", (True, False, False)),
            ("team_writer", (True, True, False)),
            ("team_admin", (True, True, True)),
        )
        for actor, expected in cases:
            with self.subTest(actor=actor):
                user = self.actors[actor]
                result = (access.can_view(user, repo), access.can_push(user, repo), access.can_manage(user, repo))
                self.assertEqual(result, expected)


class OrganizationAccessTests(AccessTestCase):
    def test_members_read_everything_when_the_switch_is_on(self):
        with patch.object(access, "ORG_MEMBERS_READ_ALL", True):
            for actor, expected in (("member", READ), ("team_writer", WRITE), ("creator", ADMIN), ("stranger", NONE)):
                with self.subTest(actor=actor):
                    self.assertIs(get_access(self.actors[actor], self.repos["org_private"]), expected)
            self.assert_visible_matches_access()

    def test_highest_grant_of_several_teams_wins(self):
        user = self.grant(READ)
        self.grant(ADMIN, user)
        self.grant(WRITE, user)
        self.assertIs(get_access(user, self.repos["org_private"]), ADMIN)
        self.assertEqual(list(visible_to(user)).count(self.repos["org_private"]), 1)

    def test_grant_covers_only_its_own_repository(self):
        other = RepositoryFactory(owner_user=None, owner_org=self.org, private=True)
        self.assertIs(get_access(self.actors["team_admin"], other), NONE)
        self.assertNotIn(other, visible_to(self.actors["team_admin"]))

    def test_creator_and_team_member_lose_access_when_they_leave(self):
        for actor in ("creator", "team_admin"):
            with self.subTest(actor=actor):
                user = self.actors[actor]
                self.org.memberships.filter(user=user).delete()
                self.assertIs(get_access(user, self.repos["org_private"]), NONE)
                self.assertIs(get_access(user, self.repos["org_public"]), READ)
                self.assertNotIn(self.repos["org_private"], visible_to(user))

    def test_admin_gets_nothing_from_a_relation_to_other_repositories(self):
        admin = self.grant(ADMIN, self.actors["admin"])
        self.assertIs(get_access(admin, self.repos["org_private"]), NONE)
        self.assertNotIn(self.repos["org_private"], visible_to(admin))


class AccessQueryCountTests(AccessTestCase):
    def test_get_access_needs_at_most_two_queries(self):
        cases = (
            ("anonymous", "org_private", 0),
            ("personal_owner", "personal_private", 0),
            ("admin", "official_private", 0),
            ("org_owner", "org_private", 0),
            ("stranger", "org_private", 1),
            ("creator", "org_private", 1),
            ("team_writer", "org_private", 2),
        )
        for actor, name, queries in cases:
            with self.subTest(actor=actor, repo=name):
                repo = Repository.objects.select_related("owner_org").get(pk=self.repos[name].pk)
                with self.assertNumQueries(queries):
                    get_access(self.actors[actor], repo)

    def test_visible_to_is_one_query(self):
        with self.assertNumQueries(1):
            list(visible_to(self.actors["team_writer"]))


class RequireAccessTests(AccessTestCase):
    def test_enough_access_passes_without_a_log(self):
        with self.assertNoLogs(access.logger, "WARNING"):
            access.require_access(self.actors["team_writer"], self.repos["org_private"], WRITE)
            access.require_access(self.actors["anonymous"], self.repos["org_public"], READ)

    def test_refusal_is_404_when_hidden_and_403_when_visible(self):
        cases = (
            ("anonymous", "org_private", READ, Http404),
            ("member", "org_private", ADMIN, Http404),
            ("anonymous", "org_public", WRITE, PermissionDenied),
            ("team_reader", "org_private", WRITE, PermissionDenied),
            ("team_writer", "org_private", ADMIN, PermissionDenied),
        )
        for actor, name, level, error in cases:
            with self.subTest(actor=actor, repo=name, level=level):
                user, repo = self.actors[actor], self.repos[name]
                with self.assertRaises(error), self.assertLogs(access.logger, "WARNING") as logs:
                    access.require_access(user, repo, level)
                record = logs.records[0]
                self.assertEqual(record.getMessage(), "Access denied")
                self.assertEqual(
                    (record.user, record.repo, record.required_access),
                    (user.username, repo.registry_path, level.name),
                )
