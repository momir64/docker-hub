from django.conf import settings

from apps.repositories.enums import AccessLevel, Visibility


def docker_commands(repo, access, pull_tag="latest"):
    """The Docker CLI commands that work with this access, in the order somebody pushing the first image needs them."""
    host = settings.REGISTRY_PUBLIC_HOST
    path = f"{host}/{repo.registry_path}"
    image = f"{path}:latest"
    can_push = access >= AccessLevel.WRITE
    commands = []
    if can_push or repo.visibility == Visibility.PRIVATE:
        commands.append(("Log in", f"docker login {host}"))
    if can_push:
        commands += [
            ("Tag a local image", f"docker tag local-image {image}"),
            ("Push", f"docker push {image}"),
        ]
    return [*commands, ("Pull", f"docker pull {path}:{pull_tag}")]
