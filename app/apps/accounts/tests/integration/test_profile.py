from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.tests.factories import UserFactory
from apps.core.badges import Badge
from apps.repositories.enums import Visibility
from apps.repositories.models import Repository
from apps.repositories.tests.factories import RepositoryFactory, StarFactory

LOGIN = reverse("accounts:login")
PASSWORD_CHANGE = reverse("accounts:password_change")
PROFILE = reverse("accounts:profile")
PROFILE_EDIT = reverse("accounts:profile_edit")
SERVICES_LOGGER = "apps.accounts.services"


class ProfileTests(TestCase):
    def open_profile(self, **fields):
        self.client.force_login(UserFactory(**fields))
        return self.client.get(PROFILE)

    def test_every_role_sees_its_own_data(self):
        UserFactory(username="stranger", bio="Somebody else")
        roles = (
            ("user", {}, "User"),
            ("admin", {"admin": True}, "Admin"),
            ("owner", {"super_admin": True}, "Super admin"),
        )
        for number, (name, trait, label) in enumerate(roles, start=1):
            with self.subTest(role=label):
                response = self.open_profile(
                    username=f"{name}account",
                    first_name="Ana",
                    last_name=f"Number{number}",
                    bio=f"Bio of {name}",
                    date_joined=datetime(2026, 3, number, 14, 5, tzinfo=UTC),
                    **trait,
                )
                self.assertContains(response, f"<h1>{name}account</h1>", html=True)
                self.assertContains(response, f"<dd>Ana Number{number}</dd>", html=True)
                self.assertContains(response, f"<dd>{name}account@example.com</dd>", html=True)
                self.assertContains(response, f"<dd>Bio of {name}</dd>", html=True)
                self.assertContains(response, f"<dd>{label}</dd>", html=True)
                self.assertContains(response, f"<dd><code>{name}account</code></dd>", html=True)
                self.assertContains(response, f"<dd>2026-03-0{number} 14:05 UTC</dd>", html=True)
                self.assertNotContains(response, "Somebody else")

    def test_empty_name_and_bio_are_shown_as_not_set(self):
        self.assertContains(self.open_profile(), "<dd>Not set</dd>", count=2, html=True)

    def test_bio_is_escaped(self):
        self.assertContains(self.open_profile(bio="<b>bold</b>"), "&lt;b&gt;bold&lt;/b&gt;")

    def test_only_the_badges_of_the_user_are_shown(self):
        response = self.open_profile(verified_publisher=True)
        self.assertContains(response, Badge.VERIFIED_PUBLISHER.label)
        self.assertNotContains(response, Badge.SPONSORED_OSS.label)

        response = self.open_profile(verified_publisher=True, sponsored_oss=True)
        self.assertContains(response, Badge.VERIFIED_PUBLISHER.label)
        self.assertContains(response, Badge.SPONSORED_OSS.label)

        self.assertNotContains(self.open_profile(), 'class="badge')

    def test_page_links_to_the_edit_and_the_password_change(self):
        response = self.open_profile()
        self.assertContains(response, f'class="btn btn-primary" href="{PROFILE_EDIT}"')
        self.assertContains(response, f'class="btn btn-outline-secondary" href="{PASSWORD_CHANGE}"')

    def test_anonymous_visitor_is_sent_to_login(self):
        self.assertRedirects(self.client.get(PROFILE), f"{LOGIN}?next={PROFILE}", fetch_redirect_response=False)


class StarredRepositoriesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = UserFactory(username="alice")

    def setUp(self):
        self.client.force_login(self.alice)

    def star(self, count):
        return [StarFactory(user=self.alice).repository for _ in range(count)]

    def test_lists_only_the_stars_of_the_user_with_the_count_of_everybody(self):
        web = StarFactory(user=self.alice, repository__name="web").repository
        StarFactory(repository=web)
        other = StarFactory().repository
        response = self.client.get(PROFILE)
        self.assertContains(response, "Starred repositories")
        self.assertContains(response, f'<a href="{web.get_absolute_url()}">{web}</a>', html=True)
        self.assertContains(response, " 2 stars<")
        self.assertNotContains(response, other.get_absolute_url())

    def test_repository_turned_private_disappears_and_comes_back(self):
        repo = StarFactory(user=self.alice, repository=RepositoryFactory(official=True, name="nginx")).repository
        for visibility, listed in ((Visibility.PRIVATE, []), (Visibility.PUBLIC, [repo])):
            with self.subTest(visibility=visibility):
                Repository.objects.update(visibility=visibility)
                self.assertEqual(list(self.client.get(PROFILE).context["page_obj"]), listed)

    def test_empty_state(self):
        self.assertContains(self.client.get(PROFILE), "You have no starred repositories yet.")

    def test_last_updated_first_with_twelve_per_page(self):
        repos = self.star(13)
        now = timezone.now()
        for number, repo in enumerate(repos):
            Repository.objects.filter(pk=repo.pk).update(updated_at=now - timedelta(hours=number))
        response = self.client.get(PROFILE)
        self.assertEqual(list(response.context["page_obj"]), repos[:12])
        self.assertContains(response, 'href="?page=2"')
        self.assertEqual(list(self.client.get(f"{PROFILE}?page=2").context["page_obj"]), repos[12:])
        self.assertEqual(self.client.get(f"{PROFILE}?page=3").status_code, 404)

    def test_number_of_queries_does_not_grow_with_the_list(self):
        # Session, user, count and the page itself.
        for count in (2, 8):
            self.star(count)
            with self.subTest(count=count), self.assertNumQueries(4):
                self.client.get(PROFILE)

    def test_admins_have_no_list(self):
        for trait in ("admin", "super_admin"):
            with self.subTest(role=trait):
                self.client.force_login(UserFactory(**{trait: True}))
                self.assertNotContains(self.client.get(PROFILE), "tarred repositories")


class ProfileEditTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = UserFactory(username="alice", first_name="Alice", last_name="Smith", bio="Old bio")
        UserFactory(username="bobby")

    def setUp(self):
        self.client.force_login(self.user)

    def submit(self, **changes):
        data = {"first_name": "Ana", "last_name": "Jones", "email": "ana@example.com", "bio": "New bio"}
        return self.client.post(PROFILE_EDIT, data | changes)

    def assert_unchanged(self):
        self.user.refresh_from_db()
        self.assertEqual(
            (self.user.first_name, self.user.last_name, self.user.email, self.user.bio),
            ("Alice", "Smith", "alice@example.com", "Old bio"),
        )

    def test_form_starts_with_the_current_values(self):
        response = self.client.get(PROFILE_EDIT)
        for value in ("Alice", "Smith", "alice@example.com", "Old bio"):
            self.assertContains(response, f'value="{value}"')
        self.assertNotContains(response, 'name="username"')
        self.assertContains(response, f'class="btn btn-link" href="{PROFILE}"')

    def test_edit_is_saved_logged_and_shown_on_the_profile(self):
        with self.assertLogs(SERVICES_LOGGER, "INFO") as logs:
            response = self.submit()
        self.assertRedirects(response, PROFILE, fetch_redirect_response=False)
        self.assertEqual(
            [(record.levelname, record.getMessage(), record.user) for record in logs.records],
            [("INFO", "Profile updated", "alice")],
        )
        profile = self.client.get(PROFILE)
        for text in ("Your profile has been updated.", "Ana Jones", "ana@example.com", "New bio"):
            self.assertContains(profile, text)

    def test_every_role_can_edit_its_profile(self):
        for trait in ("admin", "super_admin"):
            with self.subTest(role=trait):
                user = UserFactory(**{trait: True})
                self.client.force_login(user)
                self.assertRedirects(self.submit(email=user.email), PROFILE)
                user.refresh_from_db()
                self.assertEqual(user.first_name, "Ana")

    def test_username_role_and_badges_in_the_request_are_ignored(self):
        self.submit(username="mallory", role="SUPER_ADMIN", verified_publisher="on")
        self.user.refresh_from_db()
        self.assertEqual((self.user.username, self.user.role), ("alice", "USER"))
        self.assertFalse(self.user.verified_publisher)

    def test_refused_edit_shows_the_error_and_changes_nothing(self):
        cases = (
            ({"email": "Bobby@example.com"}, "An account with this email already exists."),
            ({"email": ""}, "This field is required."),
            ({"bio": "x" * 201}, "at most 200 characters"),
        )
        for changes, message in cases:
            with self.subTest(changes=list(changes)), self.assertNoLogs(SERVICES_LOGGER, "INFO"):
                response = self.submit(**changes)
                self.assertContains(response, message)
                self.assertContains(response, 'value="Ana"')
                self.assert_unchanged()

    def test_email_taken_after_the_form_check_is_a_form_error(self):
        with patch("apps.accounts.forms.profile.validate_new_email"), self.assertNoLogs(SERVICES_LOGGER, "INFO"):
            response = self.submit(email="bobby@example.com")
        self.assertFormError(response.context["form"], "email", "An account with this email already exists.")
        self.assert_unchanged()

    def test_anonymous_visitor_is_sent_to_login(self):
        self.client.logout()
        for method in (self.client.get, self.client.post):
            with self.subTest(method=method.__name__):
                self.assertRedirects(
                    method(PROFILE_EDIT), f"{LOGIN}?next={PROFILE_EDIT}", fetch_redirect_response=False
                )
