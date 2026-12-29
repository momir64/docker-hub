from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.accounts.tests.factories import UserFactory
from apps.organizations.models import Organization
from apps.organizations.tests.factories import MembershipFactory, OrganizationFactory, TemporaryMediaMixin, image_file

LIST = reverse("organizations:list")
CREATE = reverse("organizations:create")
SERVICES_LOGGER = "apps.organizations.services"


def image_url(organization):
    return reverse("organizations:image", kwargs={"namespace": organization.namespace})


class OrganizationListTests(TemporaryMediaMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = UserFactory(username="alice")

    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)

    def test_shows_only_the_organizations_of_the_user_by_name(self):
        OrganizationFactory(namespace="zeta", name="Beta", owner=self.user)
        MembershipFactory(user=self.user, organization=OrganizationFactory(namespace="acme", name="acme corporation"))
        OrganizationFactory(namespace="other", name="Somebody else")
        response = self.client.get(LIST)
        shown = [organization.namespace for organization in response.context["organizations"]]
        self.assertEqual(shown, ["acme", "zeta"])
        self.assertContains(response, reverse("organizations:detail", kwargs={"namespace": "acme"}))
        self.assertContains(response, "acme corporation")
        self.assertNotContains(response, "Somebody else")

    def test_card_shows_the_image_the_description_and_the_badges(self):
        organization = OrganizationFactory(
            owner=self.user, description="Rockets & more", image=image_file(), verified_publisher=True
        )
        response = self.client.get(LIST)
        self.assertContains(response, f'src="{image_url(organization)}"')
        self.assertContains(response, "Rockets &amp; more")
        self.assertContains(response, "badge-verified")

    def test_number_of_queries_does_not_grow_with_the_list(self):
        OrganizationFactory(owner=self.user)
        with CaptureQueriesContext(connection) as queries:
            self.client.get(LIST)
        OrganizationFactory.create_batch(3, owner=self.user)
        with self.assertNumQueries(len(queries)):
            self.client.get(LIST)

    def test_empty_list_has_the_create_button(self):
        response = self.client.get(LIST)
        self.assertContains(response, "No organizations yet")
        self.assertContains(response, f'href="{CREATE}"')

    def test_admins_go_to_the_admin_list_and_anonymous_visitors_to_login(self):
        for role in ("admin", "super_admin"):
            self.client.force_login(UserFactory(**{role: True}))
            with self.subTest(role=role):
                self.assertRedirects(
                    self.client.get(LIST), reverse("organizations:admin_list"), fetch_redirect_response=False
                )
        self.client.logout()
        self.assertRedirects(self.client.get(LIST), f"{reverse('accounts:login')}?next={LIST}")


class OrganizationImageTests(TemporaryMediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.image = image_file()
        self.organization = OrganizationFactory(namespace="acme", image=self.image)
        self.member = MembershipFactory(organization=self.organization).user
        self.url = image_url(self.organization)

    def test_owner_and_members_get_the_file(self):
        for user in (self.organization.owner, self.member):
            self.client.force_login(user)
            with self.subTest(user=user.username):
                response = self.client.get(self.url)
                self.assertEqual(b"".join(response.streaming_content), self.image.file.getvalue())
                self.assertEqual(response["Content-Type"], "image/png")
                self.assertEqual(response["Cache-Control"], "private, no-cache")

    @override_settings(MEDIA_ACCEL_REDIRECT=True)
    def test_nginx_gets_the_path_of_the_file(self):
        self.client.force_login(self.member)
        response = self.client.get(self.url)
        self.assertEqual(response["X-Accel-Redirect"], f"/protected-media/{self.organization.image.name}")
        self.assertEqual(response.content, b"")
        self.assertNotIn("Content-Type", response)

    def test_everybody_else_gets_404_and_anonymous_visitors_go_to_login(self):
        for user in (UserFactory(), UserFactory(admin=True), UserFactory(super_admin=True)):
            for accelerated in (True, False):
                self.client.force_login(user)
                with (
                    self.subTest(role=user.role, accelerated=accelerated),
                    self.settings(MEDIA_ACCEL_REDIRECT=accelerated),
                ):
                    response = self.client.get(self.url)
                    self.assertEqual(response.status_code, 404)
                    self.assertNotIn("X-Accel-Redirect", response)
        self.client.logout()
        self.assertRedirects(self.client.get(self.url), f"{reverse('accounts:login')}?next={self.url}")

    def test_organization_without_an_image_and_a_lost_file_give_404(self):
        self.client.force_login(self.organization.owner)
        self.organization.image.storage.delete(self.organization.image.name)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        without_image = OrganizationFactory(owner=self.organization.owner)
        self.assertEqual(self.client.get(image_url(without_image)).status_code, 404)

    def test_file_has_no_public_address(self):
        self.client.force_login(self.organization.owner)
        self.assertEqual(self.client.get(self.organization.image.url).status_code, 404)


class OrganizationCreateTests(TemporaryMediaMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = UserFactory(username="alice")

    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)

    def test_page_shows_a_form_that_can_upload_a_file(self):
        response = self.client.get(CREATE)
        self.assertContains(response, 'enctype="multipart/form-data"')
        for field in ("namespace", "name", "description", "image"):
            self.assertContains(response, f'name="{field}"')

    def test_creates_the_organization_with_the_owner_as_member_and_logs_it(self):
        data = {"namespace": "Acme", "name": "Acme Corporation", "description": "Rockets", "image": image_file()}
        with self.assertLogs(SERVICES_LOGGER, "INFO") as logs:
            response = self.client.post(CREATE, data)
        self.assertRedirects(
            response, reverse("organizations:detail", kwargs={"namespace": "acme"}), fetch_redirect_response=False
        )
        organization = Organization.objects.get(namespace="acme")
        self.assertEqual(
            (organization.owner, organization.name, organization.description),
            (self.user, "Acme Corporation", "Rockets"),
        )
        self.assertTrue(organization.memberships.filter(user=self.user).exists())
        self.assertTrue(organization.image.storage.exists(organization.image.name))
        self.assertEqual([record.getMessage() for record in logs.records], ["Organization created"])

    def test_invalid_form_is_shown_again_with_the_errors_and_the_typed_values(self):
        OrganizationFactory(namespace="acme")
        data = {"namespace": "acme", "name": "Acme", "description": "Rockets", "image": image_file("logo.png", "GIF")}
        response = self.client.post(CREATE, data)
        self.assertContains(response, "This namespace is already taken.")
        self.assertContains(response, "Upload a valid PNG, JPG or WebP file.")
        self.assertContains(response, "Rockets")
        self.assertEqual(Organization.objects.count(), 1)

    def test_error_of_the_service_is_shown_under_its_field(self):
        error = ValidationError({"namespace": ValidationError("This namespace is already taken.", code="name_taken")})
        with patch("apps.organizations.views.organizations.create_organization", side_effect=error):
            response = self.client.post(CREATE, {"namespace": "acme", "name": "Acme"})
        self.assertFormError(response.context["form"], "namespace", "This namespace is already taken.")

    def test_admins_are_forbidden_and_anonymous_visitors_go_to_login(self):
        for role in ("admin", "super_admin"):
            self.client.force_login(UserFactory(**{role: True}))
            with self.subTest(role=role):
                self.assertEqual(self.client.get(CREATE).status_code, 403)
                self.assertEqual(self.client.post(CREATE, {"namespace": "acme", "name": "Acme"}).status_code, 403)
        self.client.logout()
        self.assertRedirects(self.client.post(CREATE), f"{reverse('accounts:login')}?next={CREATE}")
        self.assertFalse(Organization.objects.exists())


class OrganizationPageTests(TemporaryMediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.organization = OrganizationFactory(
            namespace="acme",
            name="Acme Corporation",
            description="Rockets & more",
            image=image_file(),
            verified_publisher=True,
        )
        self.member = MembershipFactory(organization=self.organization).user

    def url(self, page):
        return reverse(f"organizations:{page}", kwargs={"namespace": "acme"})

    def tabs(self, response):
        return [(tab["label"], tab["active"]) for tab in response.context["tabs"]]

    def test_header_shows_the_image_the_name_the_description_and_the_badges(self):
        self.client.force_login(self.member)
        response = self.client.get(self.url("detail"))
        for text in ("Acme Corporation", "Rockets &amp; more", "badge-verified", f'src="{self.url("image")}"'):
            self.assertContains(response, text)

    def test_only_the_owner_sees_the_settings_tab(self):
        tabs = [("Repositories", True), ("Members", False), ("Teams", False)]
        self.client.force_login(self.member)
        self.assertEqual(self.tabs(self.client.get(self.url("detail"))), tabs)
        self.client.force_login(self.organization.owner)
        response = self.client.get(self.url("detail"))
        self.assertEqual(self.tabs(response), [*tabs, ("Settings", False)])
        self.assertContains(response, f'href="{self.url("settings")}"')

    def test_other_tabs_keep_the_header_and_hide_the_repositories(self):
        repositories = "The repositories of the organization"
        self.client.force_login(self.organization.owner)
        self.assertContains(self.client.get(self.url("detail")), repositories)
        for page, label in (("members", "Members"), ("teams", "Teams"), ("settings", "Settings")):
            with self.subTest(page=page):
                response = self.client.get(self.url(page))
                self.assertContains(response, "Rockets &amp; more")
                self.assertNotContains(response, repositories)
                self.assertEqual([name for name, active in self.tabs(response) if active], [label])


class OrganizationSettingsTests(TemporaryMediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.organization = OrganizationFactory(
            namespace="acme", name="Acme Corporation", description="Old", image=image_file()
        )
        self.storage, self.old_image = self.organization.image.storage, self.organization.image.name
        self.url = reverse("organizations:settings", kwargs={"namespace": "acme"})
        self.client.force_login(self.organization.owner)

    def post(self, **data):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(self.url, {"name": "Acme Inc.", "description": "New"} | data)
        self.organization.refresh_from_db()
        return response

    def test_form_shows_the_current_values_and_no_field_for_the_namespace(self):
        response = self.client.get(self.url)
        self.assertContains(response, "Old</textarea>")
        self.assertContains(response, 'name="remove_image"')
        self.assertContains(response, 'value="Acme Corporation"')
        self.assertNotContains(response, 'name="namespace"')

    def test_owner_replaces_the_name_the_description_and_the_image(self):
        with self.assertLogs(SERVICES_LOGGER, "INFO") as logs:
            response = self.post(image=image_file("new.png"))
        self.assertRedirects(response, reverse("organizations:detail", kwargs={"namespace": "acme"}))
        self.assertEqual((self.organization.name, self.organization.description), ("Acme Inc.", "New"))
        self.assertTrue(self.storage.exists(self.organization.image.name))
        self.assertFalse(self.storage.exists(self.old_image))
        self.assertEqual([record.getMessage() for record in logs.records], ["Organization updated"])

    def test_success_is_shown_once_in_the_corner(self):
        corner = '<div class="message-corner">'
        response = self.client.post(self.url, {"name": "Acme Inc.", "description": "New"}, follow=True)
        html = response.content.decode().split(corner)[1].split("<section")[0]
        self.assertIn("Organization Acme Inc. has been updated.", html)
        self.assertIn("messages.js", html)
        self.assertNotContains(self.client.get(self.url), "has been updated")

    def test_owner_removes_the_image(self):
        self.post(remove_image="on")
        self.assertFalse(self.organization.image)
        self.assertFalse(self.storage.exists(self.old_image))
        self.assertNotContains(self.client.get(self.url), 'name="remove_image"')

    def test_the_namespace_never_changes(self):
        self.post(namespace="other")
        self.assertEqual((self.organization.namespace, self.organization.name), ("acme", "Acme Inc."))

    def test_name_is_required(self):
        self.assertContains(self.post(name=""), "This field is required.")
        self.assertEqual(self.organization.name, "Acme Corporation")

    def test_invalid_form_is_shown_again_and_changes_nothing(self):
        response = self.post(description="a" * 201, image=image_file("logo.png", "GIF"))
        self.assertContains(response, "Upload a valid PNG, JPG or WebP file.")
        self.assertEqual((self.organization.description, self.organization.image.name), ("Old", self.old_image))

    def test_member_cannot_change_anything(self):
        self.client.force_login(MembershipFactory(organization=self.organization).user)
        self.assertEqual(self.post().status_code, 403)
        self.assertEqual((self.organization.name, self.organization.description), ("Acme Corporation", "Old"))
