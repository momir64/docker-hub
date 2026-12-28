from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import Role, User
from apps.accounts.tests.factories import PASSWORD, UserFactory

HOME = reverse("core:home")
LOGIN = reverse("accounts:login")
LOGOUT = reverse("accounts:logout")
REGISTER = reverse("accounts:register")
EXPLORE = reverse("explore:search")
LOGGER = "apps.accounts.views.auth"


class LoginTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = UserFactory(username="alice", email="alice@example.com")

    def login(self, identifier="alice", password=PASSWORD, url=LOGIN):
        return self.client.post(url, {"identifier": identifier, "password": password})

    def signed_in(self):
        return "_auth_user_id" in self.client.session

    def test_page_shows_the_form_without_the_sidebar(self):
        response = self.client.get(LOGIN)
        self.assertContains(response, 'name="identifier"')
        self.assertContains(response, 'name="password"')
        self.assertContains(response, f'href="{REGISTER}"')
        self.assertNotContains(response, "c-sidebar-nav")

    def test_correct_password_signs_in_and_goes_home(self):
        with self.assertLogs(LOGGER, "INFO") as logs:
            response = self.login()
        self.assertRedirects(response, HOME, fetch_redirect_response=False)
        self.assertTrue(self.signed_in())
        self.assertEqual([record.getMessage() for record in logs.records], ["Login"])

    def test_username_or_email_in_any_case_signs_in(self):
        for identifier in ("ALICE", "alice@example.com", "Alice@Example.COM"):
            with self.subTest(identifier=identifier):
                self.client.logout()
                self.login(identifier)
                self.assertTrue(self.signed_in())

    def test_user_who_must_change_the_password_signs_in_and_is_sent_to_the_change(self):
        UserFactory(username="bobby", must_change_password=True)
        self.login("bobby")
        self.assertTrue(self.signed_in())
        self.assertRedirects(self.client.get(HOME), reverse("accounts:password_change"))

    def test_wrong_password_is_refused_and_logged_without_the_password(self):
        with self.assertLogs(LOGGER, "WARNING") as logs:
            response = self.login(password="wrong-password")
        self.assertContains(response, "Wrong username, email or password.")
        self.assertFalse(self.signed_in())
        self.assertEqual([record.getMessage() for record in logs.records], ["Login failed for 'alice'"])

    def test_unknown_user_is_refused_and_logged_the_same_way(self):
        with self.assertLogs(LOGGER, "WARNING") as logs:
            response = self.login("nobody@example.com")
        self.assertContains(response, "Wrong username, email or password.")
        self.assertEqual([record.getMessage() for record in logs.records], ["Login failed for 'nobody@example.com'"])

    def test_empty_form_is_not_logged_as_a_failed_login(self):
        with self.assertNoLogs(LOGGER, "WARNING"):
            self.assertContains(self.login("", ""), "This field is required.")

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


class RegisterTests(TestCase):
    def register(self, **overrides):
        data = {
            "username": "alice",
            "email": "alice@example.com",
            "first_name": "",
            "last_name": "",
            "password": PASSWORD,
            "password_confirmation": PASSWORD,
        }
        return self.client.post(REGISTER, data | overrides)

    def assert_refused(self, response, message):
        self.assertContains(response, message)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_page_shows_the_form_without_the_sidebar(self):
        response = self.client.get(REGISTER)
        for field in ("username", "email", "first_name", "last_name", "password", "password_confirmation"):
            self.assertContains(response, f'name="{field}"')
        self.assertContains(response, f'href="{LOGIN}"')
        self.assertNotContains(response, "c-sidebar-nav")

    def test_new_user_is_saved_signed_in_and_sent_to_the_page_of_the_role(self):
        with self.assertLogs("apps.accounts.services", "INFO") as logs:
            response = self.register(username="Alice", first_name="Alice")
        user = User.objects.get()
        self.assertEqual((user.username, user.email, user.first_name), ("alice", "alice@example.com", "Alice"))
        self.assertEqual(user.role, Role.USER)
        self.assertEqual(self.client.session["_auth_user_id"], str(user.pk))
        self.assertEqual([record.getMessage() for record in logs.records], ["User registered"])
        self.assertRedirects(response, HOME, fetch_redirect_response=False)
        self.assertRedirects(self.client.get(HOME), reverse("repositories:mine"))

    def test_registered_user_can_log_out_and_back_in_with_the_email(self):
        self.register()
        self.client.post(LOGOUT)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.client.post(LOGIN, {"identifier": "Alice@Example.com", "password": PASSWORD})
        self.assertIn("_auth_user_id", self.client.session)

    def test_duplicate_registration_is_refused(self):
        UserFactory(username="alice", email="alice@example.com")
        response = self.register()
        self.assert_refused(response, "This username is already taken.")
        self.assertContains(response, "An account with this email already exists.")
        self.assertEqual(User.objects.count(), 1)

    def test_error_of_the_service_is_shown_on_the_form(self):
        error = ValidationError({"username": ValidationError("Taken in the meantime.", code="name_taken")})
        with patch("apps.accounts.views.auth.register_user", side_effect=error):
            self.assert_refused(self.register(), "Taken in the meantime.")

    def test_passwords_are_not_sent_back(self):
        response = self.register(password_confirmation="An0ther-pass-word")
        self.assert_refused(response, "The passwords do not match.")
        self.assertNotContains(response, PASSWORD)

    def test_signed_in_user_cannot_register_another_account(self):
        self.client.force_login(UserFactory(username="bobby"))
        self.assertRedirects(self.register(), HOME, fetch_redirect_response=False)
        self.assertFalse(User.objects.filter(username="alice").exists())
