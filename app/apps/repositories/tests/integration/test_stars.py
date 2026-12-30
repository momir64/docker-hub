from django.test import TestCase
from django.urls import reverse

from apps.accounts.tests.factories import PASSWORD, UserFactory
from apps.organizations.tests.factories import MembershipFactory
from apps.repositories import services
from apps.repositories.models import Star
from apps.repositories.tests.factories import RepositoryFactory, StarFactory

LOGIN = reverse("accounts:login")


def star_url(repo):
    return f"{repo.get_absolute_url()}star/"


class RepositoryStarTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = UserFactory(username="alice")
        cls.bobby = UserFactory(username="bobby")
        cls.acme = MembershipFactory(user=cls.alice, organization__name="acme").organization
        cls.web = RepositoryFactory(owner_user=cls.bobby, name="web")
        cls.secret = RepositoryFactory(owner_user=cls.bobby, name="secret", private=True)
        cls.api = RepositoryFactory(owner_user=None, owner_org=cls.acme, name="api")
        cls.nginx = RepositoryFactory(official=True, name="nginx")

    def setUp(self):
        self.client.force_login(self.alice)

    def test_star_and_unstar_on_both_routes(self):
        for repo in (self.web, self.nginx):
            for count, message in ((1, "starred"), (0, "unstarred")):
                with self.subTest(repo=repo.registry_path, message=message):
                    with self.assertLogs(services.logger, "INFO") as logs:
                        response = self.client.post(star_url(repo), follow=True)
                    self.assertRedirects(response, repo.get_absolute_url())
                    self.assertContains(response, f"Repository {repo} has been {message}.")
                    self.assertContains(response, f'<dd class="mb-0">{count}</dd>', html=True)
                    self.assertEqual(repo.stars.filter(user=self.alice).count(), count)
                    self.assertEqual(logs.records[0].getMessage(), f"Repository {message}")

    def test_unstar_keeps_the_stars_of_others(self):
        StarFactory(user=self.alice, repository=self.web)
        kept = StarFactory(repository=self.web)
        self.client.post(star_url(self.web))
        self.assertEqual(list(Star.objects.all()), [kept])

    def test_own_and_organization_repositories_are_forbidden(self):
        for user, repo in ((self.bobby, self.web), (self.bobby, self.secret), (self.alice, self.api)):
            with self.subTest(user=user.username, repo=repo.registry_path):
                self.client.force_login(user)
                self.assertEqual(self.client.post(star_url(repo)).status_code, 403)
        self.assertFalse(Star.objects.exists())

    def test_admins_are_forbidden(self):
        for admin in (UserFactory(admin=True), UserFactory(super_admin=True)):
            for repo in (self.web, self.nginx):
                with self.subTest(role=admin.role, repo=repo.registry_path):
                    self.client.force_login(admin)
                    self.assertEqual(self.client.post(star_url(repo)).status_code, 403)
        self.assertFalse(Star.objects.exists())

    def test_hidden_and_missing_repositories_are_not_found(self):
        for url in (star_url(self.secret), "/r/bobby/missing/star/", "/_/missing/star/"):
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url).status_code, 404)
        self.assertFalse(Star.objects.exists())

    def test_get_only_redirects_to_the_repository(self):
        for repo in (self.web, self.nginx):
            with self.subTest(repo=repo.registry_path):
                self.assertRedirects(self.client.get(star_url(repo)), repo.get_absolute_url())
        self.assertFalse(Star.objects.exists())

    def test_anonymous_visitor_logs_in_and_lands_on_the_repository(self):
        self.client.logout()
        for repo in (self.web, self.secret):
            with self.subTest(repo=repo.registry_path):
                url = star_url(repo)
                self.assertRedirects(self.client.post(url), f"{LOGIN}?next={url}", fetch_redirect_response=False)
        login = f"{LOGIN}?next={star_url(self.web)}"
        response = self.client.post(login, {"identifier": "alice", "password": PASSWORD}, follow=True)
        self.assertRedirects(response, self.web.get_absolute_url())
        self.assertFalse(Star.objects.exists())
