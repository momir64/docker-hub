import hashlib

from apps.registry.client import RegistryClient, TagInfo
from apps.registry.exceptions import RegistryNotFound, RegistryUnavailable

OCI_MANIFEST = "application/vnd.oci.image.manifest.v1+json"


class MockRegistryClient(RegistryClient):
    """A registry in memory for tests and local work, with the behavior of the real one."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.repositories: dict[str, dict[str, TagInfo]] = {}
        self.calls: list[tuple[str, ...]] = []
        self._down = False

    def push(self, path, tag, *, digest=None, size_bytes=1000, media_type=OCI_MANIFEST):
        """Play a `docker push`. The same digest may be pushed under several tags."""
        if digest is None:
            content = f"{path}:{tag}:{size_bytes}:{media_type}"
            digest = "sha256:" + hashlib.sha256(content.encode()).hexdigest()
        info = TagInfo(digest=digest, size_bytes=size_bytes, media_type=media_type)
        self.repositories.setdefault(path, {})[tag] = info
        return info

    def simulate_down(self, down=True):
        self._down = down

    def list_tags(self, path):
        self._record("list_tags", path)
        return sorted(self.repositories.get(path, {}))

    def get_tag_info(self, path, tag):
        self._record("get_tag_info", path, tag)
        try:
            return self.repositories[path][tag]
        except KeyError:
            raise RegistryNotFound(f"{path}:{tag} does not exist in the registry") from None

    def delete_tag(self, path, tag):
        self._record("delete_tag", path, tag)
        self.repositories.get(path, {}).pop(tag, None)

    def delete_manifest(self, path, digest):
        self._record("delete_manifest", path, digest)
        if path in self.repositories:
            tags = self.repositories[path]
            self.repositories[path] = {tag: info for tag, info in tags.items() if info.digest != digest}

    def ping(self):
        self.calls.append(("ping",))
        return not self._down

    def _record(self, *call):
        self.calls.append(call)
        if self._down:
            raise RegistryUnavailable("The registry is down (simulated)")
