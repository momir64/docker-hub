from django.core.management.base import BaseCommand, CommandError

from apps.registry.exceptions import RegistryError, RegistryUnavailable
from apps.registry.sync import find_repository, sync_repository
from apps.repositories.models import Repository


class Command(BaseCommand):
    help = "Make the tags in the database equal to the tags in the registry."

    def add_arguments(self, parser):
        parser.add_argument("--repository", metavar="PATH", help="only this one, <owner>/<name> or <name>")

    def handle(self, *args, **options):
        results, failed = [], []
        for repo in self.repositories(options["repository"]):
            try:
                results.append(sync_repository(repo))
            except RegistryUnavailable as error:
                raise CommandError(f"The registry is unavailable, stopped at {repo.registry_path}.") from error
            except RegistryError as error:
                failed.append(repo.registry_path)
                self.stderr.write(f"{repo.registry_path}: {error}")

        added, updated, removed = (sum(getattr(r, name) for r in results) for name in ("added", "updated", "removed"))
        self.stdout.write(
            f"Repositories synced: {len(results)}. Tags added: {added}, updated: {updated}, removed: {removed}."
        )
        if failed:
            raise CommandError(f"Repositories that failed: {len(failed)}.")

    def repositories(self, path):
        if path is None:
            return Repository.objects.select_related("owner_user", "owner_org").order_by("pk")
        repo = find_repository(path)
        if repo is None:
            raise CommandError(f"Repository {path} does not exist.")
        return [repo]
