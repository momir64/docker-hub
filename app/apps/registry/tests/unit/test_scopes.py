from django.contrib.auth.models import AnonymousUser
from django.test import SimpleTestCase, TestCase

from apps.accounts.tests.factories import UserFactory
from apps.organizations.tests.factories import MembershipFactory, OrganizationFactory
from apps.registry.scopes import Scope, allowed_actions, parse_scope, split_name
from apps.repositories.tests.factories import RepositoryFactory


class ParseScopeTests(SimpleTestCase):
    def test_valid(self):
        cases = {
            "repository:alice/app:pull,push": Scope("repository", "alice/app", ("pull", "push")),
            "repository:alice/app:push,pull": Scope("repository", "alice/app", ("push", "pull")),
            "repository:nginx:pull": Scope("repository", "nginx", ("pull",)),
            "repository:alice/app:pull,pull,,push": Scope("repository", "alice/app", ("pull", "push")),
            "registry:catalog:*": Scope("registry", "catalog", ("*",)),
            "repository:localhost:8080/app:pull": Scope("repository", "localhost:8080/app", ("pull",)),
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(parse_scope(text), expected)

    def test_malformed(self):
        for text in ("", ":", "::", "repository", "repository:alice/app", "repository::pull", ":alice/app:pull",
                     "repository:alice/app:", "repository:alice/app:,"):
            with self.subTest(text=text):
                self.assertIsNone(parse_scope(text))


class SplitNameTests(SimpleTestCase):
    def test_one_component_is_official_and_two_have_an_owner(self):
        self.assertEqual(split_name("nginx"), (None, "nginx"))
        self.assertEqual(split_name("alice/my-app"), ("alice", "my-app"))

    def test_other_names(self):
        for name in ("", "/", "/app", "alice/", "alice/team/app", "bob/app", "Alice/app", "alice/App", "alice/a",
                     "alice/app\0", "alice/app\n", "localhost:8080/app"):
            with self.subTest(name=name):
                self.assertIsNone(split_name(name))


class AllowedActionsTests(TestCase):
    """Repositories that exist are covered by the matrix of the token endpoint."""

    @classmethod
    def setUpTestData(cls):
        cls.alice = UserFactory(username="alice")
        cls.organization = OrganizationFactory(namespace="acme", name="Acme Corporation")
        cls.member = MembershipFactory(organization=cls.organization).user

    def actions(self, user, name, *requested):
        return allowed_actions(user, Scope("repository", name, requested or ("pull", "push")))

    def test_new_repository_in_an_own_namespace(self):
        for user, name in (
            (self.alice, "alice/new"), (self.member, "acme/new"), (self.organization.owner, "acme/new")
        ):
            with self.subTest(name=name, user=user.username):
                self.assertEqual(self.actions(user, name), ["pull", "push"])

    def test_new_repository_elsewhere(self):
        admin = UserFactory(username="boss", admin=True)
        for user, name in (
            (AnonymousUser(), "alice/new"),
            (self.member, "alice/new"),
            (self.alice, "acme/new"),
            (self.alice, "nobody/new"),
            (self.alice, "newofficial"),
            (self.alice, "alice/x"),
            (self.alice, "alice/team/new"),
            (admin, "boss/new"),
            (admin, "newofficial"),
        ):
            with self.subTest(name=name, user=user.get_username()):
                self.assertEqual(self.actions(user, name), [])

    def test_private_repository_of_the_organization_is_not_new(self):
        RepositoryFactory(organization=True, owner_org=self.organization, name="secret", private=True)
        self.assertEqual(self.actions(self.member, "acme/secret"), [])

    def test_keeps_the_requested_order_and_only_what_was_requested(self):
        self.assertEqual(self.actions(self.alice, "alice/new", "push", "pull"), ["push", "pull"])
        self.assertEqual(self.actions(self.alice, "alice/new", "pull"), ["pull"])

    def test_never_more_than_pull_and_push(self):
        RepositoryFactory(owner_user=self.alice, name="app")
        self.assertEqual(self.actions(self.alice, "alice/app", "pull", "push", "delete", "*"), ["pull", "push"])
        for kind, name in (("registry", "catalog"), ("repository(plugin)", "alice/app"), ("other", "alice/app")):
            with self.subTest(type=kind):
                self.assertEqual(allowed_actions(self.alice, Scope(kind, name, ("*", "pull", "push"))), [])
