import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import Role, User
from apps.accounts.tests.factories import PASSWORD, UserFactory

NEW_PASSWORD = "An0ther-pass-word"
HOME = reverse("core:home")
LOGIN = reverse("accounts:login")
LOGOUT = reverse("accounts:logout")
PASSWORD_CHANGE = reverse("accounts:password_change")
PROFILE = reverse("accounts:profile")


def form_data(old_password, new_password):
    return {"old_password": old_password, "new_password1": new_password, "new_password2": new_password}


class SuperAdminFirstLoginTests(TestCase):
    def setUp(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "password.txt"
            with override_settings(SUPER_ADMIN_PASSWORD_FILE=path):
                call_command("setup_super_admin", stdout=StringIO())
            self.password = path.read_text(encoding="utf-8")
        self.user = User.objects.get(role=Role.SUPER_ADMIN)
        response = self.client.post(LOGIN, {"identifier": self.user.username, "password": self.password})
        self.assertRedirects(response, HOME, fetch_redirect_response=False)

    def test_home_redirects_to_the_password_change(self):
        self.assertRedirects(self.client.get(HOME), PASSWORD_CHANGE)

    def test_same_password_is_refused(self):
        response = self.client.post(PASSWORD_CHANGE, form_data(self.password, self.password))
        self.assertContains(response, "must be different from the old one")
        self.user.refresh_from_db()
        self.assertTrue(self.user.must_change_password)
        self.assertRedirects(self.client.get(HOME), PASSWORD_CHANGE)

    def test_new_password_opens_the_site_and_keeps_the_session(self):
        with self.assertLogs("apps.accounts.views.password", "INFO") as logs:
            response = self.client.post(PASSWORD_CHANGE, form_data(self.password, NEW_PASSWORD))
        self.assertRedirects(response, HOME, fetch_redirect_response=False)
        self.assertEqual([record.getMessage() for record in logs.records], ["Password changed"])

        self.user.refresh_from_db()
        self.assertFalse(self.user.must_change_password)
        self.assertTrue(self.user.check_password(NEW_PASSWORD))

        home = self.client.get(HOME, follow=True)
        self.assertTemplateUsed(home, "repositories/official_list/official_list.html")
        self.assertEqual(home.context["user"], self.user)
        self.assertIn("Your password has been changed.", home.content.decode())

    def test_health_and_logout_work_while_the_change_is_forced(self):
        self.assertEqual(self.client.get(reverse("core:health")).content, b"ok")
        self.assertRedirects(self.client.post(LOGOUT), HOME, fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_forced_page_offers_logout_and_no_way_around(self):
        response = self.client.get(PASSWORD_CHANGE)
        self.assertContains(response, f'action="{LOGOUT}"')
        self.assertNotContains(response, f'href="{PROFILE}"')
        self.assertNotContains(response, "c-sidebar-nav")


class VoluntaryPasswordChangeTests(TestCase):
    def test_page_offers_cancel_instead_of_logout(self):
        self.client.force_login(UserFactory())
        response = self.client.get(PASSWORD_CHANGE)
        self.assertContains(response, f'href="{PROFILE}"')
        self.assertNotContains(response, f'action="{LOGOUT}"')

    def test_wrong_old_password_is_refused(self):
        user = UserFactory()
        self.client.force_login(user)
        response = self.client.post(PASSWORD_CHANGE, form_data("wrong-password", NEW_PASSWORD))
        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.check_password(PASSWORD))

    def test_anonymous_visitor_is_sent_to_login(self):
        response = self.client.get(PASSWORD_CHANGE)
        self.assertRedirects(
            response, f"{LOGIN}?next={PASSWORD_CHANGE}", fetch_redirect_response=False
        )
