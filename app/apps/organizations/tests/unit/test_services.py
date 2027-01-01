from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import SimpleTestCase, TestCase
from PIL import Image

from apps.accounts.tests.factories import UserFactory
from apps.organizations import permissions, services
from apps.organizations.models import Membership, Organization
from apps.organizations.tests.factories import (
    MembershipFactory,
    OrganizationFactory,
    TemporaryMediaMixin,
    image_file,
)
from apps.repositories.tests.factories import RepositoryFactory


def error_codes(error):
    return {field: [item.code for item in errors] for field, errors in error.error_dict.items()}


def stored_files():
    return [path for path in Path(settings.MEDIA_ROOT).rglob("*") if path.is_file()]


class CreateOrganizationTests(TemporaryMediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.owner = UserFactory(username="alice")

    def create(self, **overrides):
        values = {"owner": self.owner, "namespace": "acme", "name": "Acme Corporation"}
        return services.create_organization(**(values | overrides))

    def assert_refused(self, codes, **overrides):
        count = Organization.objects.count()
        with self.assertNoLogs(services.logger, "INFO"), self.assertRaises(ValidationError) as caught:
            self.create(**overrides)
        self.assertEqual(error_codes(caught.exception), codes)
        self.assertEqual(Organization.objects.count(), count)
        self.assertEqual(stored_files(), [])

    def test_creates_the_organization_with_its_owner_as_member_and_logs_it(self):
        with self.assertLogs(services.logger, "INFO") as logs:
            self.create(namespace="ACME", description="Rockets")
        organization = Organization.objects.get(namespace="acme")
        self.assertEqual(
            (organization.owner, organization.name, organization.description),
            (self.owner, "Acme Corporation", "Rockets"),
        )
        self.assertFalse(organization.image)
        self.assertEqual([membership.user for membership in organization.memberships.all()], [self.owner])
        record = logs.records[0]
        self.assertEqual(
            (record.levelname, record.getMessage(), record.user, record.org),
            ("INFO", "Organization created", "alice", "acme"),
        )

    def test_image_is_stored_under_a_random_name(self):
        image = image_file("my logo.png")
        self.create(image=image)
        organization = Organization.objects.get(namespace="acme")
        self.assertRegex(organization.image.name, r"^orgs/[0-9a-f]{32}\.png$")
        self.assertEqual([path.read_bytes() for path in stored_files()], [image.file.getvalue()])

    def test_extension_of_the_stored_file_follows_the_content(self):
        organization = self.create(image=image_file("logo.png", "WEBP"))
        self.assertTrue(organization.image.name.endswith(".webp"))

    def test_photo_with_more_pictures_is_stored_as_a_jpg(self):
        image = image_file("photo.jpeg", "MPO")
        self.assertEqual(Image.open(image).format, "MPO")
        organization = self.create(image=image)
        self.assertTrue(organization.image.name.endswith(".jpg"))

    def test_invalid_values_are_refused(self):
        self.assert_refused({"namespace": ["invalid_name"]}, namespace="abc", image=image_file())
        self.assert_refused({"namespace": ["reserved_name"]}, namespace="Library", image=image_file())
        self.assert_refused({"name": ["min_length"]}, name="A", image=image_file())
        self.assert_refused({"name": ["max_length"]}, name="A" * 51, image=image_file())
        self.assert_refused({"description": ["max_length"]}, description="a" * 201, image=image_file())
        self.assert_refused({"image": ["invalid_image"]}, image=image_file("logo.png", "GIF"))

    def test_namespace_of_an_organization_a_user_or_an_official_repository_is_taken(self):
        OrganizationFactory(namespace="umbrella")
        UserFactory(username="bobby")
        RepositoryFactory(official=True, name="nginx")
        for namespace in ("umbrella", "BOBBY", "nginx"):
            with self.subTest(namespace=namespace):
                self.assert_refused({"namespace": ["name_taken"]}, namespace=namespace)

    def test_two_organizations_may_have_the_same_name(self):
        OrganizationFactory(namespace="umbrella", name="Acme Corporation")
        self.create()
        self.assertEqual(Organization.objects.filter(name="Acme Corporation").count(), 2)

    def test_namespace_taken_after_the_check_is_refused_and_leaves_no_file(self):
        OrganizationFactory(namespace="acme")
        with patch.object(services, "is_name_taken", side_effect=[False, True]):
            self.assert_refused({"namespace": ["name_taken"]}, image=image_file())

    def test_other_database_errors_are_not_hidden(self):
        with (
            patch.object(Organization.objects, "create_with_owner", side_effect=IntegrityError),
            self.assertRaises(IntegrityError),
        ):
            self.create()

    def test_admins_cannot_own_an_organization(self):
        for role in ("admin", "super_admin"):
            admin = UserFactory(**{role: True})
            with (
                self.subTest(role=role),
                self.assertLogs(services.logger, "WARNING") as logs,
                self.assertRaises(PermissionDenied),
            ):
                self.create(owner=admin)
            self.assertEqual(logs.records[0].user, admin.username)
        self.assertFalse(Organization.objects.exists())


class UpdateOrganizationTests(TemporaryMediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.organization = OrganizationFactory(namespace="acme", description="Old", image=image_file())
        self.old_image = self.organization.image.name

    def update(self, **values):
        with self.captureOnCommitCallbacks(execute=True):
            services.update_organization(self.organization, **({"name": "New name", "description": "New"} | values))
        self.organization.refresh_from_db()

    def test_name_and_description_change_and_the_namespace_and_the_image_stay(self):
        with self.assertLogs(services.logger, "INFO") as logs:
            self.update()
        self.assertEqual((self.organization.name, self.organization.description), ("New name", "New"))
        self.assertEqual((self.organization.namespace, self.organization.image.name), ("acme", self.old_image))
        self.assertEqual(len(stored_files()), 1)
        record = logs.records[0]
        self.assertEqual((record.getMessage(), record.org), ("Organization updated", "acme"))

    def test_new_image_replaces_the_old_file(self):
        image = image_file("new.webp", "WEBP")
        self.update(image=image)
        self.assertNotEqual(self.organization.image.name, self.old_image)
        self.assertEqual([path.read_bytes() for path in stored_files()], [image.file.getvalue()])

    def test_removed_image_is_deleted(self):
        self.update(remove_image=True)
        self.assertFalse(self.organization.image)
        self.assertEqual(stored_files(), [])

    def test_removing_without_an_image_does_nothing(self):
        self.update(remove_image=True)
        self.update(remove_image=True)
        self.assertFalse(self.organization.image)

    def test_old_file_stays_until_the_commit(self):
        with self.captureOnCommitCallbacks():
            services.update_organization(self.organization, name="Acme", description="New", remove_image=True)
        self.assertEqual(len(stored_files()), 1)

    def test_invalid_values_change_nothing(self):
        cases = (
            ({"name": ["min_length"]}, {"name": "a"}),
            ({"name": ["max_length"]}, {"name": "a" * 51}),
            ({"description": ["max_length"]}, {"description": "a" * 201}),
            ({"image": ["invalid_image"]}, {"image": image_file("logo.png", "GIF")}),
        )
        for codes, values in cases:
            with self.subTest(codes=codes):
                with self.assertNoLogs(services.logger, "INFO"), self.assertRaises(ValidationError) as caught:
                    self.update(**values)
                self.assertEqual(error_codes(caught.exception), codes)
                self.organization.refresh_from_db()
                self.assertEqual((self.organization.description, self.organization.image.name), ("Old", self.old_image))
                self.assertEqual(len(stored_files()), 1)


class AddMemberTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.organization = OrganizationFactory(namespace="acme", owner__username="alice")
        cls.owner = cls.organization.owner
        cls.user = UserFactory(username="bobby")

    def assert_refused(self, code, user):
        count = Membership.objects.count()
        with self.assertNoLogs(services.logger, "INFO"), self.assertRaises(ValidationError) as caught:
            services.add_member(self.organization, user, actor=self.owner)
        self.assertEqual(caught.exception.code, code)
        self.assertEqual(Membership.objects.count(), count)

    def test_owner_adds_a_user_and_it_is_logged(self):
        with self.assertLogs(services.logger, "INFO") as logs:
            membership = services.add_member(self.organization, self.user, actor=self.owner)
        self.assertEqual((membership.organization, membership.user), (self.organization, self.user))
        self.assertTrue(self.organization.memberships.filter(user=self.user).exists())
        found = [(line.getMessage(), line.org, line.target_user, line.actor) for line in logs.records]
        self.assertEqual(found, [("Member added", "acme", "bobby", "alice")])

    def test_only_the_owner_adds_members(self):
        actors = {
            "member": MembershipFactory(organization=self.organization).user,
            "owner of another organization": OrganizationFactory().owner,
            "the user": self.user,
            "admin": UserFactory(admin=True),
            "super admin": UserFactory(super_admin=True),
        }
        for name, actor in actors.items():
            with (
                self.subTest(actor=name),
                self.assertLogs(permissions.logger, "WARNING") as logs,
                self.assertRaises(PermissionDenied),
            ):
                services.add_member(self.organization, self.user, actor=actor)
            self.assertEqual((logs.records[0].user, logs.records[0].action), (actor.username, "member_add"))
        self.assertFalse(self.organization.memberships.filter(user=self.user).exists())

    def test_admins_cannot_be_members(self):
        for role in ("admin", "super_admin"):
            with self.subTest(role=role):
                self.assert_refused("not_regular_user", UserFactory(**{role: True}))

    def test_members_and_the_owner_cannot_be_added_again(self):
        member = MembershipFactory(organization=self.organization).user
        for user in (member, self.owner):
            with self.subTest(user=user.username):
                self.assert_refused("already_member", user)

    def test_member_of_another_organization_can_be_added(self):
        user = MembershipFactory().user
        services.add_member(self.organization, user, actor=self.owner)
        self.assertEqual(user.memberships.count(), 2)


class ValidateImageTests(SimpleTestCase):
    def assert_refused(self, code, image):
        with self.assertRaises(ValidationError) as caught:
            services.validate_image(image)
        self.assertEqual(caught.exception.code, code)

    def test_allowed_formats_give_the_extension_of_the_content(self):
        for image_format, extension in (("PNG", "png"), ("JPEG", "jpg"), ("WEBP", "webp")):
            with self.subTest(format=image_format):
                self.assertEqual(services.validate_image(image_file("logo.png", image_format)), extension)

    def test_other_formats_are_refused_whatever_the_name_says(self):
        for image_format in ("GIF", "BMP", "TIFF"):
            with self.subTest(format=image_format):
                self.assert_refused("invalid_image", image_file("logo.png", image_format))

    def test_files_that_are_not_images_are_refused(self):
        png = image_file().file.getvalue()
        for content in (b"", b"<script>alert(1)</script>", png[: len(png) // 2]):
            with self.subTest(content=content[:10]):
                self.assert_refused("invalid_image", SimpleUploadedFile("logo.png", content))

    def test_size_limit_is_two_megabytes(self):
        image = image_file()
        image.size = services.MAX_IMAGE_SIZE
        services.validate_image(image)
        image.size += 1
        with patch.object(Image, "open") as opened:
            self.assert_refused("image_too_large", image)
        opened.assert_not_called()
