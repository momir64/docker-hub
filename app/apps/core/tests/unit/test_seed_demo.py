from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from apps.accounts.models import Role, User
from apps.accounts.tests.factories import UserFactory
from apps.core.management.commands.seed_demo import FILLER_USERS, INDEX, PASSWORD, USERS, remove_demo_data
from apps.organizations.models import Membership, Organization, Team, TeamMembership
from apps.organizations.tests.factories import OrganizationFactory
from apps.repositories.access import AccessLevel, visible_to
from apps.repositories.enums import Visibility
from apps.repositories.models import Repository, Star, Tag, TeamRepositoryPermission
from apps.repositories.tests.factories import RepositoryFactory, StarFactory, TagFactory

MODELS = (User, Organization, Membership, Team, TeamMembership, Repository, Tag, Star, TeamRepositoryPermission)


def seed(*args):
    stdout = StringIO()
    call_command("seed_demo", *args, stdout=stdout)
    return stdout.getvalue()


def all_rows():
    return {model.__name__: sorted(model.objects.values_list("pk", flat=True)) for model in MODELS}


class SeedDemoTests(TestCase):
    def test_loads_the_accounts_organizations_and_repositories_of_the_task(self):
        seed()
        self.assertEqual(User.objects.count(), len(USERS) + len(FILLER_USERS))
        self.assertEqual(
            set(User.objects.filter(username__in=USERS).values_list("username", "role")),
            {
                ("demoadmin", Role.ADMIN),
                ("alice", Role.USER),
                ("bobby", Role.USER),
                ("carla", Role.USER),
                ("dylan", Role.USER),
            },
        )
        verified = User.objects.filter(verified_publisher=True).values_list("username", flat=True)
        sponsored = User.objects.filter(sponsored_oss=True).values_list("username", flat=True)
        self.assertEqual((list(verified), list(sponsored)), (["alice"], ["bobby"]))
        self.assertEqual(Organization.objects.get(sponsored_oss=True).namespace, "globex")
        self.assertLessEqual(
            {"alice", "bobby", "carla"},
            set(Membership.objects.filter(organization__namespace="acme").values_list("user__username", flat=True)),
        )
        repositories = {repo.registry_path: repo.visibility for repo in Repository.objects.all()}
        private = ("alice/notes", "acme/secret", "hardened")
        public = ("alice/web", "acme/api", "globex/site", "bobby/tools", "nginx", "python")
        self.assertEqual({repositories[path] for path in private}, {Visibility.PRIVATE})
        self.assertEqual({repositories[path] for path in public}, {Visibility.PUBLIC})
        self.assertFalse(Tag.objects.filter(repository__name="tools").exists())
        multi_platform = Tag.objects.filter(media_type=INDEX).values_list("repository__name", flat=True)
        official = Repository.objects.official().exclude(name="hardened").values_list("name", flat=True)
        self.assertEqual(set(multi_platform), set(official))

    def test_every_list_has_a_second_page(self):
        seed()
        alice = User.objects.get(username="alice")
        public = Repository.objects.public()
        self.assertGreater(visible_to(alice).belonging_to(alice).count(), 12)
        self.assertGreater(public.count(), 12)
        self.assertGreater(public.official().count(), 12)
        self.assertGreater(Repository.objects.filter(owner_org__namespace="acme").count(), 12)
        self.assertGreater(Tag.objects.filter(repository__name="builds").count(), 25)
        self.assertGreater(User.objects.filter(role=Role.USER).count(), 20)
        self.assertGreater(Organization.objects.count(), 20)
        self.assertGreater(Membership.objects.filter(organization__namespace="acme").count(), 12)

    def test_the_filler_data_has_private_repositories_and_different_star_counts(self):
        seed()
        private = Repository.objects.filter(visibility=Visibility.PRIVATE, owner_user__username__in=FILLER_USERS)
        self.assertTrue(private.exists())
        popular = ("nginx", "python", "redis", "postgres")
        stars = [Star.objects.filter(repository__is_official=True, repository__name=name).count() for name in popular]
        self.assertEqual(stars, sorted(set(stars), reverse=True))
        self.assertGreater(stars[0], 20)

    def test_every_row_passes_the_model_validators(self):
        seed()
        for model in (User, Organization, Team, Repository, Tag):
            for row in model.objects.all():
                with self.subTest(model=model.__name__, row=str(row)):
                    row.full_clean()

    def test_only_the_named_accounts_can_sign_in(self):
        seed()
        for user in User.objects.all():
            with self.subTest(user.username):
                self.assertEqual(user.check_password(PASSWORD), user.username in USERS)

    def test_stars_follow_the_star_rule(self):
        seed()
        self.assertTrue(Star.objects.exists())
        for star in Star.objects.select_related("user", "repository"):
            with self.subTest(user=star.user.username, repo=star.repository.registry_path):
                repo = star.repository
                self.assertEqual(repo.visibility, Visibility.PUBLIC)
                self.assertNotEqual(repo.owner_user, star.user)
                self.assertFalse(star.user.memberships.filter(organization=repo.owner_org).exists())

    def test_two_tags_can_share_one_image(self):
        seed()
        latest, version = Tag.objects.filter(repository__name="nginx", name__in=["latest", "1.31"])
        self.assertEqual((latest.digest, latest.size_bytes), (version.digest, version.size_bytes))
        self.assertEqual(Tag.objects.filter(digest=latest.digest).count(), 2)

    def test_the_last_push_orders_the_repositories(self):
        seed()
        newer = Repository.objects.get(owner_org__namespace="acme", name="api")
        older = Repository.objects.get(owner_org__namespace="globex", name="site")
        self.assertGreater(newer.updated_at, older.updated_at)

    def test_second_run_creates_nothing_new(self):
        seed()
        before = all_rows()
        seed()
        self.assertEqual(all_rows(), before)

    def test_second_run_restores_the_password_and_what_was_removed(self):
        seed()
        alice = User.objects.get(username="alice")
        alice.set_password("Changed-during-testing-1")
        alice.save()
        Tag.objects.filter(repository__owner_user__username="alice", repository__name="web", name="latest").delete()
        Membership.objects.filter(user__username="bobby").delete()
        seed()
        alice.refresh_from_db()
        self.assertTrue(alice.check_password(PASSWORD))
        web = Repository.objects.get(owner_user__username="alice", name="web")
        latest, version = web.tags.filter(name__in=["latest", "2.0"])
        self.assertEqual(latest.digest, version.digest)
        self.assertTrue(Membership.objects.filter(user__username="bobby").exists())

    def test_reset_removes_the_demo_data_only(self):
        real_admin = UserFactory(admin=True)
        real_repo = RepositoryFactory(name="web")
        TagFactory(repository=real_repo)
        StarFactory(repository=real_repo)
        OrganizationFactory()
        RepositoryFactory(official=True, name="custom", created_by=real_admin)
        before = all_rows()
        seed()
        remove_demo_data()
        self.assertEqual(all_rows(), before)

    def test_reset_also_removes_what_the_demo_accounts_made_afterwards(self):
        seed()
        admin, alice = (User.objects.get(username=name) for name in ("demoadmin", "alice"))
        RepositoryFactory(official=True, name="custom", created_by=admin)
        OrganizationFactory(owner=alice)
        remove_demo_data()
        self.assertEqual(all_rows(), {model.__name__: [] for model in MODELS})

    def test_reset_keeps_real_data_the_demo_accounts_took_part_in(self):
        organization = OrganizationFactory()
        seed()
        bobby = User.objects.get(username="bobby")
        Membership.objects.create(organization=organization, user=bobby)
        repository = RepositoryFactory(owner_user=None, owner_org=organization, created_by=bobby)
        seed("--reset")
        repository.refresh_from_db()
        self.assertIsNone(repository.created_by)
        self.assertEqual(
            list(Membership.objects.filter(organization=organization).values_list("user", flat=True)),
            [organization.owner_id],
        )

    def test_reset_undoes_the_changes_a_second_run_keeps(self):
        seed()
        secret = Repository.objects.filter(owner_org__namespace="acme", name="secret")
        grants = TeamRepositoryPermission.objects.filter(team__name="readers")
        secret.update(visibility=Visibility.PUBLIC)
        grants.update(access=AccessLevel.WRITE)
        seed()
        self.assertEqual(secret.get().visibility, Visibility.PUBLIC)
        self.assertEqual(set(grants.values_list("access", flat=True)), {AccessLevel.WRITE})
        seed("--reset")
        self.assertEqual(secret.get().visibility, Visibility.PRIVATE)
        self.assertEqual(set(grants.values_list("access", flat=True)), {AccessLevel.READ})

    def test_a_demo_account_with_a_new_email_is_still_recognized(self):
        seed()
        User.objects.filter(username="alice").update(email="alice@elsewhere.test")
        seed()
        seed("--reset")
        self.assertEqual(User.objects.get(username="alice").email, "alice@demo.test")

    def test_reset_keeps_and_names_an_account_it_no_longer_recognizes(self):
        seed()
        alice = User.objects.get(username="alice")
        alice.email = "alice@elsewhere.test"
        alice.set_password("Changed-during-testing-1")
        alice.save()
        before = all_rows()
        with self.assertRaisesMessage(CommandError, "'alice' is already used"):
            seed("--reset")
        self.assertEqual(all_rows(), before)

    def test_demo_data_can_be_loaded_again_after_a_reset(self):
        seed()
        seed("--reset")
        seed()
        self.assertEqual(User.objects.count(), len(USERS) + len(FILLER_USERS))

    def test_a_name_used_by_real_data_stops_the_command_without_changes(self):
        cases = {
            "user": lambda: UserFactory(username="alice"),
            "email": lambda: UserFactory(email="alice@demo.test"),
            "organization as a user name": lambda: OrganizationFactory(namespace="bobby"),
            "organization": lambda: OrganizationFactory(namespace="acme"),
            "official repository": lambda: RepositoryFactory(official=True, name="nginx", created_by=None),
            "user named like an official repository": lambda: UserFactory(username="python"),
            "official repository named like an organization": lambda: RepositoryFactory(official=True, name="globex"),
        }
        for label, create in cases.items():
            with self.subTest(label):
                taken = create()
                before = all_rows()
                with self.assertRaisesMessage(CommandError, "is not demo data"):
                    seed()
                self.assertEqual(all_rows(), before)
                taken.delete()

    def test_prints_the_accounts_and_logs_without_the_password(self):
        with self.assertLogs("apps.core.management.commands.seed_demo", "INFO") as logs:
            output = seed()
        for username in ("demoadmin", "alice", "bobby", "carla", "dylan"):
            self.assertRegex(output, rf"(?m)^{username} +{PASSWORD} ")
        self.assertIn("sync_registry removes them", output)
        self.assertNotIn(PASSWORD, "".join(logs.output))
