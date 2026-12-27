from django.test import TestCase
from django.urls import reverse

from apps.accounts.tests.factories import PASSWORD, UserFactory

HOME = reverse("core:home")
LOGIN = reverse("accounts:login")
LOGOUT = reverse("accounts:logout")
EXPLORE = reverse("explore:search")
LOGGER = "apps.accounts.views.auth"


class LoginTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = UserFactory(username="alice")

    def login(self, username="alice", password=PASSWORD, url=LOGIN):
        return self.client.post(url, {"username": username, "password": password})

    def signed_in(self):
        return "_auth_user_id" in self.client.session

    def test_page_shows_the_form_without_the_sidebar(self):
        response = self.client.get(LOGIN)
        self.assertContains(response, 'name="password"')
        self.assertNotContains(response, "c-sidebar-nav")

    def test_correct_password_signs_in_and_goes_home(self):
        with self.assertLogs(LOGGER, "INFO") as logs:
            response = self.login()
        self.assertRedirects(response, HOME, fetch_redirect_response=False)
        self.assertTrue(self.signed_in())
        self.assertEqual([record.getMessage() for record in logs.records], ["Login"])

    def test_username_is_case_insensitive(self):
        self.login(username="ALICE")
        self.assertTrue(self.signed_in())

    def test_wrong_password_is_refused_and_logged_without_the_password(self):
        with self.assertLogs(LOGGER, "WARNING") as logs:
            response = self.login(password="wrong-password")
        self.assertContains(response, "Please enter a correct username and password")
        self.assertFalse(self.signed_in())
        self.assertEqual([record.getMessage() for record in logs.records], ["Login failed for 'alice'"])

    def test_next_is_followed_only_inside_the_site(self):
        for target, expected in ((EXPLORE, EXPLORE), ("https://evil.example/", HOME)):
            with self.subTest(next=target):
                self.client.logout()
                response = self.login(url=reverse("accounts:login", query={"next": target}))
                self.assertRedirects(response, expected, fetch_redirect_response=False)

    def test_signed_in_user_is_sent_home(self):
        self.client.force_login(self.user)
        self.assertRedirects(self.client.get(LOGIN), HOME, fetch_redirect_response=False)

    def test_logout_by_post_ends_the_session(self):
        self.client.force_login(self.user)
        with self.assertLogs(LOGGER, "INFO") as logs:
            response = self.client.post(LOGOUT)
        self.assertRedirects(response, HOME, fetch_redirect_response=False)
        self.assertFalse(self.signed_in())
        self.assertEqual([record.getMessage() for record in logs.records], ["Logout"])

    def test_logout_by_get_is_refused(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(LOGOUT).status_code, 405)
        self.assertTrue(self.signed_in())

    def test_anonymous_logout_is_harmless(self):
        with self.assertNoLogs(LOGGER, "INFO"):
            self.assertRedirects(self.client.post(LOGOUT), HOME, fetch_redirect_response=False)
