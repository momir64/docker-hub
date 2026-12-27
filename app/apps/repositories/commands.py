from django.conf import settings


def docker_commands(repo):
    """The Docker CLI commands of a repository, in the order somebody pushing the first image needs them."""
    host = settings.REGISTRY_PUBLIC_HOST
    image = f"{host}/{repo.registry_path}:latest"
    return [
        ("Log in", f"docker login {host}"),
        ("Tag a local image", f"docker tag local-image {image}"),
        ("Push", f"docker push {image}"),
        ("Pull", f"docker pull {image}"),
    ]
