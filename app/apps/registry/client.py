from abc import ABC, abstractmethod
from dataclasses import dataclass

from django.conf import settings


@dataclass(frozen=True)
class TagInfo:
    digest: str
    size_bytes: int
    media_type: str


class RegistryClient(ABC):
    """What the application may ask the registry.

    `path` is the registry name of a repository: `<owner>/<name>`, or `<name>` for an official one.
    Every method except `ping` raises `RegistryUnavailable` when the registry cannot be reached and
    `RegistryError` when it refuses the request. Nothing is retried here, the caller decides what to do.
    """

    @abstractmethod
    def list_tags(self, path: str) -> list[str]:
        """Return the tag names in alphabetical order, an empty list for a repository the registry does not know."""

    @abstractmethod
    def get_tag_info(self, path: str, tag: str) -> TagInfo:
        """Return digest, size and media type of a tag. Raises `RegistryNotFound` when the tag does not exist."""

    @abstractmethod
    def delete_tag(self, path: str, tag: str) -> None:
        """Delete only this tag, and its image when no other tag uses it. A missing tag is not an error."""

    @abstractmethod
    def delete_manifest(self, path: str, digest: str) -> None:
        """Delete a manifest and with it every tag that points to it. A missing digest is not an error."""

    @abstractmethod
    def ping(self) -> bool:
        """Tell whether the registry answers. Never raises."""


_client: RegistryClient | None = None


def get_registry_client() -> RegistryClient:
    """Return the shared client: the mock with the test wiring (`UKS_TEST_DB=ON`), the HTTP client otherwise."""
    global _client
    if _client is None:
        _client = _build_client()
    return _client


def reset_registry_client() -> None:
    """Forget the shared client, so that a test starts with an empty mock."""
    global _client
    _client = None


def _build_client():
    # Both modules import this one, so they are imported here and not at the top.
    if settings.REGISTRY_USE_MOCK:
        from apps.registry.mock_client import MockRegistryClient

        return MockRegistryClient()
    from apps.registry.http_client import HttpRegistryClient

    return HttpRegistryClient(settings.REGISTRY_URL, _internal_token)


def _internal_token(scopes):
    # Imported here, because the client side of the registry must not depend on the signer.
    from apps.registry.tokens import internal_token

    return internal_token(scopes)
