import tempfile
from io import BytesIO

import factory
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image

from apps.accounts.tests.factories import UserFactory
from apps.organizations.models import Membership, Organization, Team, TeamMembership


class OrganizationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Organization

    namespace = factory.Sequence(lambda number: f"org{number}")
    # Never a valid namespace, so a test fails when the code mixes the two up.
    name = factory.Sequence(lambda number: f"Organization {number}")
    owner = factory.SubFactory(UserFactory)

    @classmethod
    def _create(cls, model_class, *args, **kwargs):
        return model_class.objects.create_with_owner(**kwargs)


class MembershipFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Membership

    user = factory.SubFactory(UserFactory)
    organization = factory.SubFactory(OrganizationFactory)


class TeamFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Team

    organization = factory.SubFactory(OrganizationFactory)
    name = factory.Sequence(lambda number: f"team{number}")


class TeamMembershipFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = TeamMembership
        skip_postgeneration_save = True

    team = factory.SubFactory(TeamFactory)
    user = factory.SubFactory(UserFactory)

    @factory.post_generation
    def organization_membership(team_membership, create, extracted, **kwargs):
        if create:
            team_membership.team.organization.memberships.get_or_create(user=team_membership.user)


def image_file(name="logo.png", image_format="PNG"):
    """An uploaded image. The name and the real format may differ."""
    content = BytesIO()
    picture = Image.new("RGB", (8, 8), "blue")
    # MPO is only an MPO with a second picture in it.
    extra = {"save_all": True, "append_images": [picture]} if image_format == "MPO" else {}
    picture.save(content, image_format, **extra)
    return SimpleUploadedFile(name, content.getvalue())


class TemporaryMediaMixin:
    """For test cases that store files: every test gets its own empty media directory."""

    def setUp(self):
        super().setUp()
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        settings = override_settings(MEDIA_ROOT=media.name)
        settings.enable()
        self.addCleanup(settings.disable)
