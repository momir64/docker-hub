from django.contrib.auth.base_user import AbstractBaseUser
from django.db import models
from django.utils import timezone

from apps.accounts.managers import UserManager
from apps.core.namespaces import validate_namespace_format


class Role(models.TextChoices):
    SUPER_ADMIN = "SUPER_ADMIN", "Super admin"
    ADMIN = "ADMIN", "Admin"
    USER = "USER", "User"


class PublisherBadges(models.Model):
    verified_publisher = models.BooleanField(default=False)
    sponsored_oss = models.BooleanField(default=False)

    class Meta:
        abstract = True


class User(PublisherBadges, AbstractBaseUser):
    Role = Role

    username = models.CharField(max_length=30, unique=True, validators=[validate_namespace_format])
    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=150, blank=True)
    last_name = models.CharField(max_length=150, blank=True)
    bio = models.CharField(max_length=200, blank=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.USER)
    must_change_password = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "username"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["email"]

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["role"],
                condition=models.Q(role=Role.SUPER_ADMIN),
                name="accounts_single_super_admin",
            ),
        ]

    @property
    def is_admin(self):
        return self.role in (Role.ADMIN, Role.SUPER_ADMIN)

    def save(self, *args, **kwargs):
        self.username = self.username.lower()
        self.email = self.email.lower()
        super().save(*args, **kwargs)
