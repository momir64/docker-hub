from uuid import uuid4

from django.core.cache import cache


def version_key(namespace):
    return f"version:{namespace}"


def get_or_set_versioned(namespace, key, ttl, builder):
    version = cache.get_or_set(version_key(namespace), lambda: uuid4().hex, None)
    return cache.get_or_set(f"{namespace}:{version}:{key}", builder, ttl)


def bump_version(namespace):
    cache.set(version_key(namespace), uuid4().hex, None)
