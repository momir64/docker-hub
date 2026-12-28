from django.conf import settings


def docker_commands(repo, pull_tag="latest"):
    """The Docker CLI commands of a repository, in the order somebody pushing the first image needs them."""
    host = settings.REGISTRY_PUBLIC_HOST
    path = f"{host}/{repo.registry_path}"
    image = f"{path}:latest"
    return [
        ("Log in", f"docker login {host}"),
        ("Tag a local image", f"docker tag local-image {image}"),
        ("Push", f"docker push {image}"),
        ("Pull", f"docker pull {path}:{pull_tag}"),
    ]
