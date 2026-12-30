from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone

from apps.core.namespaces import validate_repository_name
from apps.organizations.models import Organization, Team
from apps.repositories.enums import AccessLevel, Visibility
from apps.repositories.managers import RepositoryQuerySet, TagQuerySet


class Repository(models.Model):
    name = models.CharField(max_length=100, validators=[validate_repository_name])
    description = models.CharField(max_length=100, blank=True)
    visibility = models.CharField(max_length=7, choices=Visibility.choices, default=Visibility.PUBLIC)
    owner_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="repositories"
    )
    owner_org = models.ForeignKey(
        Organization, null=True, blank=True, on_delete=models.CASCADE, related_name="repositories"
    )
    is_official = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="created_repositories"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = RepositoryQuerySet.as_manager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(owner_user__isnull=False, owner_org__isnull=True, is_official=False)
                    | models.Q(owner_user__isnull=True, owner_org__isnull=False, is_official=False)
                    | models.Q(owner_user__isnull=True, owner_org__isnull=True, is_official=True)
                ),
                name="repositories_exactly_one_owner",
            ),
            models.UniqueConstraint(
                fields=["owner_user", "name"],
                condition=models.Q(owner_user__isnull=False),
                name="repositories_unique_user_name",
            ),
            models.UniqueConstraint(
                fields=["owner_org", "name"],
                condition=models.Q(owner_org__isnull=False),
                name="repositories_unique_org_name",
            ),
            models.UniqueConstraint(
                fields=["name"],
                condition=models.Q(is_official=True),
                name="repositories_unique_official_name",
            ),
        ]

    def __str__(self):
        return self.registry_path

    @property
    def registry_path(self):
        if self.is_official:
            return self.name
        owner = self.owner_user.username if self.owner_user_id else self.owner_org.namespace
        return f"{owner}/{self.name}"

    def get_absolute_url(self):
        if self.is_official:
            return reverse("repositories:official_detail", kwargs={"name": self.name})
        owner, name = self.registry_path.split("/")
        return reverse("repositories:detail", kwargs={"owner": owner, "name": name})


class Tag(models.Model):
    repository = models.ForeignKey(Repository, on_delete=models.CASCADE, related_name="tags")
    name = models.CharField(max_length=128)
    digest = models.CharField(max_length=150)
    size_bytes = models.PositiveBigIntegerField()
    media_type = models.CharField(max_length=255)
    pushed_at = models.DateTimeField(default=timezone.now)

    objects = TagQuerySet.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["repository", "name"], name="repositories_unique_tag_name"),
        ]

    def __str__(self):
        return f"{self.repository}:{self.name}"


class Star(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="stars")
    repository = models.ForeignKey(Repository, on_delete=models.CASCADE, related_name="stars")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "repository"], name="repositories_unique_star"),
        ]


class TeamRepositoryPermission(models.Model):
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="repository_permissions")
    repository = models.ForeignKey(Repository, on_delete=models.CASCADE, related_name="team_permissions")
    access = models.PositiveSmallIntegerField(
        choices=[
            (AccessLevel.READ, "Read-only"),
            (AccessLevel.WRITE, "Read + write"),
            (AccessLevel.ADMIN, "Admin"),
        ]
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["team", "repository"], name="repositories_unique_team_permission"),
            models.CheckConstraint(
                condition=models.Q(access__in=[AccessLevel.READ, AccessLevel.WRITE, AccessLevel.ADMIN]),
                name="repositories_stored_access_level",
            ),
        ]
