class RegistryError(Exception):
    """The registry refused a request or answered something unexpected."""


class RegistryUnavailable(RegistryError):
    """The registry cannot be reached or fails on its side, the same call may work later."""


class RegistryNotFound(RegistryError):
    """The tag or manifest does not exist in the registry."""
