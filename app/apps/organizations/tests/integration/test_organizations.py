from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from apps.accounts.tests.factories import UserFactory
from apps.organizations.models import Organization
from apps.organizations.tests.factories import OrganizationFactory, TemporaryMediaMixin, image_file

CREATE = reverse("organizations:create")
SERVICES_LOGGER = "apps.organizations.services"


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
        self.assertContains(response, "Upload a valid PNG, JPG or WebP image.")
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
