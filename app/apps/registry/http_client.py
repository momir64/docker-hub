import logging
from urllib.parse import quote

import requests

from apps.registry.client import RegistryClient, TagInfo
from apps.registry.exceptions import RegistryError, RegistryNotFound, RegistryUnavailable

logger = logging.getLogger(__name__)

MANIFEST_TYPES = (
    "application/vnd.oci.image.manifest.v1+json",
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.docker.distribution.manifest.v2+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
)
INDEX_TYPES = (
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
)
PAGE_SIZE = 100


class HttpRegistryClient(RegistryClient):
    """Talks to a Distribution registry over its HTTP API.

    `token_provider` gets a list of scopes and returns a bearer token for them.
    """

    def __init__(self, base_url, token_provider, session=None, timeout=(3.05, 10)):
        self.base_url = base_url.rstrip("/")
        self.token_provider = token_provider
        self.session = session or requests.Session()
        self.timeout = timeout

    def list_tags(self, path):
        token = self._token(path, "pull")
        tags = set()
        params = {"n": PAGE_SIZE}
        while True:
            response = self._request("GET", path, "tags/list", token, params=params)
            if response.status_code == 404 and "NAME_UNKNOWN" in self._error_codes(response):
                return []
            self._expect(response, 200)
            # "tags" is null when every tag of the repository was deleted.
            page = set(self._json(response).get("tags") or [])
            # Only a Link header announces another page, and a page without anything new ends the loop.
            if "next" not in response.links or page <= tags:
                return sorted(tags | page)
            tags |= page
            params = {"n": PAGE_SIZE, "last": max(page)}

    def get_tag_info(self, path, tag):
        token = self._token(path, "pull")
        response = self._get_manifest(path, tag, token)
        digest = response.headers.get("Docker-Content-Digest")
        if not digest:
            raise RegistryError(f"The registry sent no digest for {path}:{tag}")
        return TagInfo(
            digest=digest, size_bytes=self._size(path, response, token), media_type=self._media_type(response)
        )

    def delete_tag(self, path, tag):
        token = self._token(path, "pull,delete")
        try:
            digest = self._get_manifest(path, tag, token).headers.get("Docker-Content-Digest")
        except RegistryNotFound:
            # The tag can still be listed when only its manifest is missing.
            digest = None
        self._delete(path, tag, token)
        if not digest:
            return
        try:
            if not self._is_used(path, digest, token):
                self._delete(path, digest, token)
        except RegistryError:
            # The tag is gone, which is what was asked for. The image only takes up space.
            logger.warning("Image %s of %s was not cleaned up", digest, path, exc_info=True, extra={"repo": path})

    def delete_manifest(self, path, digest):
        self._delete(path, digest, self._token(path, "pull,delete"))

    def _is_used(self, path, digest, token):
        """Tell whether a tag points to the manifest, directly or through a multi-arch index."""
        for tag in self.list_tags(path):
            try:
                response = self._get_manifest(path, tag, token)
            except RegistryNotFound:
                continue
            children = self._json(response).get("manifests") or []
            if digest in (response.headers.get("Docker-Content-Digest"), *(child.get("digest") for child in children)):
                return True
        return False

    def _delete(self, path, reference, token):
        response = self._request("DELETE", path, f"manifests/{quote(reference, safe=':')}", token)
        if response.status_code == 404:
            return
        if response.status_code == 405:
            raise RegistryError("Deleting is disabled in the registry, set storage.delete.enabled to true")
        self._expect(response, 202)

    def ping(self):
        try:
            response = self.session.get(f"{self.base_url}/v2/", timeout=self.timeout)
        except requests.RequestException:
            return False
        return response.status_code in (200, 401)

    def _token(self, path, actions):
        return self.token_provider([f"repository:{path}:{actions}"])

    def _request(self, method, path, resource, token, *, params=None, headers=None):
        url = f"{self.base_url}/v2/{quote(path)}/{resource}"
        headers = {"Authorization": f"Bearer {token}", **(headers or {})}
        extra = {"repo": path, "method": method}
        try:
            response = self.session.request(method, url, params=params, headers=headers, timeout=self.timeout)
        except requests.RequestException as error:
            logger.exception("Registry unreachable: %s %s", method, url, extra=extra)
            raise RegistryUnavailable("The registry cannot be reached") from error
        status = response.status_code
        if status >= 500:
            logger.error("Registry failed: %s %s answered %s", method, url, status, extra=extra)
            raise RegistryUnavailable(f"The registry answered {status}")
        if status in (401, 403):
            logger.error("Registry refused the internal token: %s %s answered %s", method, url, status, extra=extra)
            raise RegistryError(f"The registry refused the internal token ({status})")
        return response

    def _get_manifest(self, path, reference, token):
        response = self._request(
            "GET",
            path,
            f"manifests/{quote(reference, safe=':')}",
            token,
            headers={"Accept": ", ".join(MANIFEST_TYPES)},
        )
        if response.status_code == 404:
            raise RegistryNotFound(f"{path}:{reference} does not exist in the registry")
        self._expect(response, 200)
        return response

    def _size(self, path, response, token):
        """Config plus layers, for a multi-arch index summed over its platforms.

        The registry accepts manifests without `layers`, `manifests` or a `size`, they count as empty.
        """
        manifest = self._json(response)
        try:
            if self._media_type(response) not in INDEX_TYPES:
                parts = [manifest["config"], *(manifest.get("layers") or [])]
                return sum(part.get("size", 0) for part in parts)
            children = [
                child["digest"] for child in manifest.get("manifests") or [] if not self._is_attestation(child)
            ]
        except (AttributeError, KeyError, TypeError) as error:
            raise RegistryError(f"The registry sent an unknown kind of manifest for {path}") from error
        total = 0
        for digest in children:
            try:
                total += self._size(path, self._get_manifest(path, digest, token), token)
            except RegistryError as error:
                # `RegistryUnavailable` has a cause only when no answer came. The size would be wrong, so the call fails.
                if isinstance(error, RegistryUnavailable) and error.__cause__:
                    raise
                # The tag itself exists, so a missing platform must not look like a missing tag. The registry also
                # accepts an entry that points to a plain blob and answers 500 when it is read.
                logger.warning(
                    "Platform manifest %s of %s cannot be read, its size is skipped",
                    digest,
                    path,
                    extra={"repo": path},
                )
        return total

    @staticmethod
    def _media_type(response):
        return response.headers.get("Content-Type", "").partition(";")[0].strip()

    @staticmethod
    def _is_attestation(child):
        platform = child.get("platform") or {}
        return platform.get("os") == "unknown" and platform.get("architecture") == "unknown"

    @staticmethod
    def _expect(response, status):
        if response.status_code != status:
            raise RegistryError(f"The registry answered {response.status_code}, expected {status}")

    @staticmethod
    def _json(response):
        try:
            data = response.json()
        except ValueError as error:
            raise RegistryError("The registry sent an answer that is not JSON") from error
        if not isinstance(data, dict):
            raise RegistryError("The registry sent an unexpected JSON answer")
        return data

    @classmethod
    def _error_codes(cls, response):
        try:
            return {error["code"] for error in cls._json(response)["errors"]}
        except (RegistryError, KeyError, TypeError):
            return set()
