from datetime import UTC, datetime, timedelta

from django.urls import reverse

from apps.repositories.models import Repository
from apps.repositories.tests.factories import RepositoryFactory, StarFactory
from apps.repositories.tests.integration.test_repositories import RepositoryPageTestCase

NOW = datetime(2026, 12, 27, 10, 30, tzinfo=UTC)
ALICE = reverse("repositories:user", kwargs={"username": "alice"})


class UserPageTests(RepositoryPageTestCase):
    def listed(self, query=""):
        response = self.client.get(f"{ALICE}{query}")
        self.assertEqual(response.status_code, 200)
        return [repo.registry_path for repo in response.context["page_obj"]]

    def test_private_repositories_only_for_the_user(self):
        # Alice also created this one, but it belongs to the organization.
        RepositoryFactory(owner_user=None, owner_org=self.acme, created_by=self.alice, name="created")
        cases = (
            ("anonymous", None, ["alice/web"]),
            ("other user", self.bobby, ["alice/web"]),
            ("the user", self.alice, ["alice/web", "alice/secret"]),
            *(("admin", admin, ["alice/web"]) for admin in self.admins),
        )
        for label, user, expected in cases:
            with self.subTest(label):
                self.sign_in(user)
                self.assertCountEqual(self.listed(), expected)

    def test_shows_the_account_without_the_email(self):
        self.alice.first_name, self.alice.last_name = "Alice", "Smith"
        self.alice.bio = "<b>Hi</b>\nthere"
        self.alice.verified_publisher = True
        self.alice.date_joined = NOW
        self.alice.save()
        StarFactory(repository=self.web)
        for user in (None, self.bobby, self.alice, self.admins[0]):
            with self.subTest(user=str(user)):
                self.sign_in(user)
                response = self.client.get(ALICE)
                for text in (
                    ">alice</h1>",
                    "Alice Smith",
                    "&lt;b&gt;Hi&lt;/b&gt;<br>there",
                    "Verified Publisher",
                    "Joined 2026-12-27 10:30 UTC",
                    'href="/r/alice/web/"',
                    "1 star<",
                ):
                    self.assertContains(response, text)
                self.assertNotContains(response, self.alice.email)

    def test_visitor_is_not_mistaken_for_the_owner(self):
        self.sign_in(self.bobby)
        response = self.client.get(ALICE)
        self.assertEqual((response.context["owner"], response.context["user"]), (self.alice, self.bobby))

    def test_unknown_username_and_admin_accounts_are_not_found(self):
        for username in ("nobody", "acme", *(admin.username for admin in self.admins)):
            with self.subTest(username=username):
                self.assertEqual(self.client.get(f"/u/{username}/").status_code, 404)

    def test_last_updated_first_with_twelve_per_page(self):
        self.sign_in(None)
        for number in range(12):
            repo = RepositoryFactory(owner_user=self.alice, name=f"repo-{number:02}")
            Repository.objects.filter(pk=repo.pk).update(updated_at=NOW - timedelta(hours=number))
        Repository.objects.filter(pk=self.web.pk).update(updated_at=NOW - timedelta(days=1))
        self.assertEqual(self.listed(), [f"alice/repo-{number:02}" for number in range(12)])
        self.assertEqual(self.listed("?page=2"), ["alice/web"])
        self.assertContains(self.client.get(ALICE), 'href="?page=2"')

    def test_empty_state(self):
        self.sign_in(None)
        self.assertNotContains(self.client.get(ALICE), "No repositories to show.")
        self.assertContains(self.client.get("/u/bobby/"), "No repositories to show.")

    def test_number_of_queries_does_not_grow_with_the_list(self):
        self.sign_in(None)
        # Owner, count and the page itself.
        for count in (2, 9):
            for _ in range(count):
                RepositoryFactory(owner_user=self.alice)
            with self.subTest(count=count), self.assertNumQueries(3):
                self.client.get(ALICE)
