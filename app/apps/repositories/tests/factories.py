from hashlib import sha256

import factory

from apps.accounts.tests.factories import UserFactory
from apps.organizations.tests.factories import OrganizationFactory, TeamFactory
from apps.repositories.enums import AccessLevel, Visibility
from apps.repositories.models import Repository, Star, Tag, TeamRepositoryPermission


class RepositoryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Repository

    name = factory.Sequence(lambda number: f"repo{number}")
    owner_user = factory.SubFactory(UserFactory)
    created_by = factory.SelfAttribute("owner_user")

    class Params:
        private = factory.Trait(visibility=Visibility.PRIVATE)
        official = factory.Trait(is_official=True, owner_user=None)
        organization = factory.Trait(owner_user=None, owner_org=factory.SubFactory(OrganizationFactory))


class TagFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Tag

    repository = factory.SubFactory(RepositoryFactory)
    name = factory.Sequence(lambda number: f"v{number}")
    digest = factory.LazyAttribute(lambda tag: f"sha256:{sha256(tag.name.encode()).hexdigest()}")
    size_bytes = 1000
    media_type = "application/vnd.oci.image.manifest.v1+json"


class StarFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Star

    user = factory.SubFactory(UserFactory)
    repository = factory.SubFactory(RepositoryFactory)


class TeamRepositoryPermissionFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = TeamRepositoryPermission

    team = factory.SubFactory(TeamFactory)
    repository = factory.SubFactory(
        RepositoryFactory, owner_user=None, owner_org=factory.SelfAttribute("..team.organization")
    )
    access = AccessLevel.READ
