import time
import uuid

import jwt
from django.conf import settings

from apps.registry.keys import kid_from_public_key, load_private_key
from apps.registry.scopes import parse_scope

TOKEN_LIFETIME = 300
INTERNAL_SUBJECT = "app-internal"


def sign_token(subject, access, expires_in=TOKEN_LIFETIME):
    """A token for the registry. `access` is granted as it is, the caller has checked the rights."""
    key = load_private_key(settings.REGISTRY_KEY_DIR)
    now = int(time.time())
    claims = {
        "iss": settings.REGISTRY_TOKEN_ISSUER,
        "sub": subject,
        "aud": settings.REGISTRY_TOKEN_SERVICE,
        "iat": now,
        "nbf": now,
        "exp": now + expires_in,
        "jti": str(uuid.uuid4()),
        "access": access,
    }
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": kid_from_public_key(key.public_key())})


def internal_token(scopes):
    """A token for the application itself with exactly the requested actions. Never hand it to a user."""
    return sign_token(INTERNAL_SUBJECT, [parse_scope(scope).as_claim() for scope in scopes])
