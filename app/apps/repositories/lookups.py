from django.shortcuts import get_object_or_404

from apps.repositories.models import Repository


def get_repository(*, name, owner=None):
    """Repository from the arguments of its URL, one without an owner is official. Access is not checked here."""
    repos = Repository.objects.select_related("owner_user", "owner_org")
    repos = repos.filtered(owner=owner) if owner else repos.official()
    return get_object_or_404(repos, name=name)
