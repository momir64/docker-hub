from unittest.mock import patch

from django.test import Client, TestCase
from django.urls import reverse

from apps.accounts import badges
from apps.accounts.tests.factories import UserFactory
from apps.repositories.tests.factories import RepositoryFactory

LOGIN = reverse("accounts:login")
USERS = reverse("accounts:user_search")


def badges_url(username):
    return reverse("accounts:user_badges", kwargs={"username": username})


class UserSearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = UserFactory(username="boss", admin=True)
        cls.super_admin = UserFactory(username="owner", super_admin=True)

    def setUp(self):
        self.client.force_login(self.admin)

    def usernames(self, **query):
        return [user.username for user in self.client.get(USERS, query).context["users"]]

    def test_only_admins_open_the_list(self):
        for user, status in ((self.admin, 200), (self.super_admin, 200), (UserFactory(), 403)):
            with self.subTest(role=user.role):
                self.client.force_login(user)
                self.assertEqual(self.client.get(USERS).status_code, status)
        self.client.logout()
        self.assertRedirects(self.client.get(USERS), f"{LOGIN}?next={USERS}", fetch_redirect_response=False)

    def test_regular_users_are_listed_by_username_without_admins(self):
        for username in ("zoran", "anna"):
            UserFactory(username=username)
        self.assertEqual(self.usernames(), ["anna", "zoran"])
        self.assertEqual(self.usernames(q="boss"), [])
        self.assertEqual(self.usernames(q="owner@"), [])

    def test_search_matches_a_part_of_the_username_or_the_email(self):
        UserFactory(username="anna", email="first@work.com")
        UserFactory(username="joanna", email="second@home.com")
        UserFactory(username="peter", email="third@work.com")
        cases = (("ann", ["anna", "joanna"]), ("ANNA", ["anna", "joanna"]), (" work ", ["anna", "peter"]), ("x", []))
        for query, expected in cases:
            with self.subTest(query=query):
                self.assertEqual(self.usernames(q=query), expected)

    def test_empty_lists_say_why_they_are_empty(self):
        self.assertContains(self.client.get(USERS), "No users yet")
        response = self.client.get(USERS, {"q": "<b>"})
        self.assertContains(response, "No users match the search.")
        self.assertContains(response, 'value="&lt;b&gt;"')

    def test_list_is_paginated_and_keeps_the_search(self):
        names = [f"user{number:02}x" for number in range(21)]
        for name in names:
            UserFactory(username=name)
        UserFactory(username="anna")
        self.assertEqual(self.usernames(q="user"), names[:20])
        self.assertEqual(self.usernames(q="user", page=2), names[20:])

        response = self.client.get(USERS, {"q": "user", "page": 2})
        self.assertContains(response, 'href="?q=user&amp;page=1"')
        self.assertContains(response, f'action="{badges_url(names[20])}?q=user&amp;page=2"', count=2)

    def test_number_of_queries_does_not_grow_with_the_list(self):
        UserFactory()
        self.client.get(USERS)
        with self.assertNumQueries(4):
            self.client.get(USERS)
        UserFactory.create_batch(5)
        with self.assertNumQueries(4):
            self.client.get(USERS)


class UserBadgesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = UserFactory(username="boss", admin=True)
        cls.user = UserFactory(username="alice")

    def setUp(self):
        self.client.force_login(self.admin)

    def switch(self, badge="VERIFIED_PUBLISHER", enabled="true", username="alice", query="", **extra):
        return self.client.post(badges_url(username) + query, {"badge": badge, "enabled": enabled}, **extra)

    def flags(self):
        self.user.refresh_from_db()
        return self.user.verified_publisher, self.user.sponsored_oss

    def test_admins_switch_each_badge_on_and_off(self):
        steps = (
            ("VERIFIED_PUBLISHER", "true", (True, False), "Verified Publisher is now on for alice."),
            ("SPONSORED_OSS", "true", (True, True), "Sponsored OSS is now on for alice."),
            ("VERIFIED_PUBLISHER", "false", (False, True), "Verified Publisher is now off for alice."),
            ("SPONSORED_OSS", "false", (False, False), "Sponsored OSS is now off for alice."),
        )
        for actor in (self.admin, UserFactory(super_admin=True)):
            self.client.force_login(actor)
            for badge, enabled, expected, message in steps:
                with self.subTest(role=actor.role, badge=badge, enabled=enabled):
                    response = self.switch(badge, enabled, follow=True)
                    self.assertContains(response, message)
                    self.assertEqual(self.flags(), expected)

    def test_list_shows_the_new_state(self):
        self.assertNotContains(self.client.get(USERS), 'aria-checked="true"')
        self.assertContains(self.switch(follow=True), 'aria-checked="true"', count=1)

    def test_admin_returns_to_the_same_page_and_search(self):
        self.assertRedirects(self.switch(), USERS, fetch_redirect_response=False)
        query = "?q=a%26b&page=2"
        self.assertRedirects(self.switch(query=query), USERS + query, fetch_redirect_response=False)

    def test_opening_the_address_changes_nothing_and_leads_to_the_list(self):
        response = self.client.get(f"{badges_url('alice')}?q=ali&badge=VERIFIED_PUBLISHER&enabled=true")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(f"{USERS}?q=ali"))
        self.assertEqual(self.flags(), (False, False))

    def test_change_is_logged_and_clears_the_explore_cache(self):
        with patch("apps.accounts.badges.bump_version") as bump_version, self.assertLogs(badges.logger, "INFO") as logs:
            self.switch()
        bump_version.assert_called_once_with("explore")
        found = [(line.getMessage(), line.target, line.actor) for line in logs.records]
        self.assertEqual(found, [("Badge changed", "alice", "boss")])

    def test_unknown_badge_shows_an_error(self):
        for badge in ("OFFICIAL", "GOLD", ""):
            with self.subTest(badge=badge):
                self.assertContains(self.switch(badge, follow=True), "This badge cannot be switched.")
                self.assertEqual(self.flags(), (False, False))

    def test_admins_and_unknown_accounts_give_404(self):
        UserFactory(username="owner", super_admin=True)
        for username in ("boss", "owner", "nobody"):
            with self.subTest(username=username):
                self.assertEqual(self.switch(username=username).status_code, 404)

    def test_others_cannot_switch_badges(self):
        self.client.force_login(self.user)
        self.assertEqual(self.switch().status_code, 403)
        self.client.logout()
        self.assertRedirects(self.switch(), f"{LOGIN}?next={badges_url('alice')}", fetch_redirect_response=False)
        self.assertEqual(self.flags(), (False, False))

    def test_post_without_a_csrf_token_fails(self):
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(self.admin)
        self.assertEqual(self.switch().status_code, 403)
        self.assertEqual(self.flags(), (False, False))

        self.client.get(USERS)
        token = self.client.cookies["csrftoken"].value
        self.assertEqual(self.switch(headers={"X-CSRFToken": token}).status_code, 302)
        self.assertEqual(self.flags(), (True, False))

    def test_badge_shows_on_the_profile_and_the_repositories_of_the_user(self):
        repository = RepositoryFactory(owner_user=self.user)
        pages = (reverse("accounts:profile"), repository.get_absolute_url())
        for enabled in ("true", "false"):
            self.client.force_login(self.admin)
            self.switch(enabled=enabled)
            self.client.force_login(self.user)
            for page in pages:
                with self.subTest(page=page, enabled=enabled):
                    html = self.client.get(page).content.decode()
                    self.assertEqual("badge-verified" in html, enabled == "true")
