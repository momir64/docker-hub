from datetime import UTC, datetime
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import Role, User
from apps.accounts.tests.factories import PASSWORD, UserFactory

HOME = reverse("core:home")
LOGIN = reverse("accounts:login")
ADMIN_LIST = reverse("accounts:admin_list")
ADMIN_CREATE = reverse("accounts:admin_create")
PASSWORD_CHANGE = reverse("accounts:password_change")
SERVICES_LOGGER = "apps.accounts.services"
NEW_PASSWORD = "An0ther-pass-word"


class AdminListTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.super_admin = UserFactory(
            username="owner", super_admin=True, date_joined=datetime(2026, 3, 1, 14, 5, tzinfo=UTC)
        )

    def setUp(self):
        self.client.force_login(self.super_admin)

    def usernames(self, **query):
        return [admin.username for admin in self.client.get(ADMIN_LIST, query).context["admins"]]

    def test_only_the_super_admin_may_open_the_list(self):
        self.assertEqual(self.client.get(ADMIN_LIST).status_code, 200)
        for user in (UserFactory(), UserFactory(admin=True)):
            with self.subTest(role=user.role):
                self.client.force_login(user)
                self.assertEqual(self.client.get(ADMIN_LIST).status_code, 403)
        self.client.logout()
        self.assertRedirects(
            self.client.get(ADMIN_LIST), f"{LOGIN}?next={ADMIN_LIST}", fetch_redirect_response=False
        )

    def test_admins_are_listed_by_username_without_regular_users(self):
        UserFactory(username="zoran", admin=True)
        UserFactory(username="anna", admin=True)
        UserFactory(username="regular")
        self.assertEqual(self.usernames(), ["anna", "owner", "zoran"])

    def test_row_shows_the_data_of_the_admin(self):
        UserFactory(
            username="anna",
            admin=True,
            must_change_password=True,
            date_joined=datetime(2026, 4, 2, 9, 30, tzinfo=UTC),
        )
        response = self.client.get(ADMIN_LIST)
        rows = (
            ("anna", "anna@example.com", "Admin", "2026-04-02 09:30 UTC", "Must change"),
            ("owner", "owner@example.com", "Super admin", "2026-03-01 14:05 UTC", "Changed"),
        )
        for row in rows:
            with self.subTest(username=row[0]):
                cells = "".join(f"<td>{cell}</td>" for cell in row[:2])
                cells += "".join(f'<td class="text-nowrap">{cell}</td>' for cell in row[2:])
                self.assertContains(response, f"<tr>{cells}</tr>", html=True)

    def test_list_is_paginated(self):
        self.assertNotContains(self.client.get(ADMIN_LIST), 'aria-label="Pages"')
        for number in range(25):
            UserFactory(username=f"admin{number:02}", admin=True)

        first = self.client.get(ADMIN_LIST)
        self.assertContains(first, "1 of 2")
        self.assertContains(first, 'href="?page=2"')
        self.assertEqual(self.usernames(), [f"admin{number:02}" for number in range(25)])

        self.assertContains(self.client.get(ADMIN_LIST, {"page": 2}), 'href="?page=1"')
        self.assertEqual(self.usernames(page=2), ["owner"])

    def test_page_links_to_the_new_administrator(self):
        self.assertContains(self.client.get(ADMIN_LIST), f'href="{ADMIN_CREATE}"')


class AdminCreateTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.super_admin = UserFactory(username="owner", super_admin=True)

    def setUp(self):
        self.client.force_login(self.super_admin)

    def submit(self, **changes):
        data = {
            "username": "newadmin",
            "email": "newadmin@example.com",
            "password": PASSWORD,
            "password_confirmation": PASSWORD,
        }
        return self.client.post(ADMIN_CREATE, data | changes)

    def test_only_the_super_admin_may_create_an_admin(self):
        self.assertEqual(self.client.get(ADMIN_CREATE).status_code, 200)
        for user in (UserFactory(), UserFactory(admin=True)):
            with self.subTest(role=user.role):
                self.client.force_login(user)
                self.assertEqual(self.client.get(ADMIN_CREATE).status_code, 403)
                self.assertEqual(self.submit().status_code, 403)
        self.client.logout()
        for response in (self.client.get(ADMIN_CREATE), self.submit()):
            self.assertRedirects(response, f"{LOGIN}?next={ADMIN_CREATE}", fetch_redirect_response=False)
        self.assertFalse(User.objects.filter(username="newadmin").exists())

    def test_admin_is_created_and_logged_without_the_password(self):
        with self.assertLogs(SERVICES_LOGGER, "INFO") as logs:
            response = self.submit()
        self.assertRedirects(response, ADMIN_LIST, fetch_redirect_response=False)

        admin = User.objects.get(username="newadmin")
        self.assertEqual((admin.email, admin.role), ("newadmin@example.com", Role.ADMIN))
        self.assertTrue(admin.must_change_password)
        self.assertTrue(admin.check_password(PASSWORD))

        self.assertEqual(
            [(record.levelname, record.getMessage(), record.user, record.admin) for record in logs.records],
            [("INFO", "Admin created", "owner", "newadmin")],
        )
        self.assertNotIn(PASSWORD, str(vars(logs.records[0])))

        page = self.client.get(ADMIN_LIST)
        self.assertContains(page, "Administrator newadmin has been created.")
        self.assertContains(page, "<td>newadmin@example.com</td>", html=True)
        self.assertNotContains(page, PASSWORD)

    def test_reserved_name_is_allowed_and_the_role_in_the_request_is_ignored(self):
        self.submit(username="official", role=Role.SUPER_ADMIN)
        self.assertEqual(User.objects.get(username="official").role, Role.ADMIN)

    def test_refused_form_shows_the_error_and_creates_nothing(self):
        cases = (
            ({"username": "owner"}, "This username is already taken."),
            ({"email": "owner@example.com"}, "An account with this email already exists."),
            ({"password_confirmation": NEW_PASSWORD}, "The passwords do not match."),
            ({"password": "12345", "password_confirmation": "12345"}, "This password is too short."),
        )
        for changes, message in cases:
            with self.subTest(changes=list(changes)), self.assertNoLogs(SERVICES_LOGGER, "INFO"):
                response = self.submit(**changes)
                self.assertContains(response, message)
                self.assertNotContains(response, PASSWORD)
                self.assertEqual(User.objects.count(), 1)

    def test_name_taken_after_the_form_check_is_a_form_error(self):
        with patch("apps.accounts.forms.auth.validate_new_username"):
            response = self.submit(username="owner")
        self.assertFormError(response.context["form"], "username", "This username is already taken.")

    def test_new_admin_must_change_the_password_at_the_first_login(self):
        self.submit()
        self.client.logout()
        self.client.post(LOGIN, {"identifier": "newadmin", "password": PASSWORD})
        for page in (HOME, reverse("accounts:profile"), reverse("repositories:official_list")):
            with self.subTest(page=page):
                self.assertRedirects(self.client.get(page), PASSWORD_CHANGE)

        self.client.post(
            PASSWORD_CHANGE,
            {"old_password": PASSWORD, "new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD},
        )
        home = self.client.get(HOME, follow=True)
        self.assertTemplateUsed(home, "repositories/official_list/official_list.html")
        self.assertContains(home, f'href="{reverse("accounts:user_search")}"', status_code=home.status_code)
        self.assertNotContains(home, f'href="{ADMIN_LIST}"', status_code=home.status_code)
        self.assertEqual(self.client.get(ADMIN_CREATE).status_code, 403)
