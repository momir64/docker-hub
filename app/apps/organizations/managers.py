from django.db import models, transaction


class OrganizationManager(models.Manager):
    def create_with_owner(self, *, owner, **fields):
        with transaction.atomic():
            organization = self.create(owner=owner, **fields)
            organization.memberships.create(user=owner)
        return organization
