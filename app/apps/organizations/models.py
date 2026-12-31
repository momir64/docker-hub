from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.validators import MinLengthValidator
from django.db import models

from apps.accounts.models import PublisherBadges
from apps.core.namespaces import validate_namespace_name
from apps.organizations.managers import OrganizationManager


def organization_image_path(organization, filename):
    return f"orgs/{uuid4().hex}{Path(filename).suffix.lower()}"


class Organization(PublisherBadges):
    # Prefix of the images and part of the addresses, it never changes. The name is only shown to people.
    namespace = models.CharField(max_length=30, unique=True, validators=[validate_namespace_name])
    name = models.CharField(max_length=50, validators=[MinLengthValidator(2)])
    description = models.CharField(max_length=200, blank=True)
    image = models.ImageField(upload_to=organization_image_path, blank=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="owned_organizations")
    created_at = models.DateTimeField(auto_now_add=True)

    objects = OrganizationManager()

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.namespace = self.namespace.lower()
        super().save(*args, **kwargs)


class Membership(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships")
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="memberships")
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "organization"], name="organizations_unique_membership"),
        ]


class Team(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="teams")
    name = models.CharField(max_length=50, validators=[MinLengthValidator(2)])
    description = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["organization", "name"], name="organizations_unique_team_name"),
        ]

    def __str__(self):
        return self.name


class TeamMembership(models.Model):
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="team_memberships")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["team", "user"], name="organizations_unique_team_membership"),
        ]
