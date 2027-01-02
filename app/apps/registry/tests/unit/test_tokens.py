import base64
import time
from unittest import mock

import jwt
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, override_settings

from apps.registry.keys import kid_from_public_key
from apps.registry.tests.keys import TemporaryKeysMixin
from apps.registry.tokens import internal_token, sign_token

ACCESS = [{"type": "repository", "name": "alice/app", "actions": ["pull", "push"]}]


@override_settings(REGISTRY_TOKEN_ISSUER="test-issuer", REGISTRY_TOKEN_SERVICE="test-service")
class TokenTests(TemporaryKeysMixin, SimpleTestCase):
    def decode(self, token):
        return jwt.decode(token, self.public_key, algorithms=["RS256"], audience="test-service", issuer="test-issuer")

    def test_claims(self):
        before = int(time.time())
        claims = self.decode(sign_token("alice", ACCESS))
        self.assertEqual(claims["sub"], "alice")
        self.assertEqual(claims["access"], ACCESS)
        self.assertEqual(claims["nbf"], claims["iat"])
        self.assertTrue(before <= claims["iat"] <= time.time())
        self.assertEqual(set(claims), {"iss", "sub", "aud", "iat", "nbf", "exp", "jti", "access"})

    def test_lives_for_300_seconds_by_default(self):
        claims = self.decode(sign_token("alice", []))
        self.assertEqual(claims["exp"] - claims["iat"], 300)
        claims = self.decode(sign_token("alice", [], expires_in=60))
        self.assertEqual(claims["exp"] - claims["iat"], 60)

    def test_expired_token_is_refused(self):
        with mock.patch("apps.registry.tokens.time.time", return_value=time.time() - 301):
            token = sign_token("alice", ACCESS)
        with self.assertRaises(jwt.ExpiredSignatureError):
            self.decode(token)

    def test_header_names_the_key(self):
        header = jwt.get_unverified_header(sign_token("alice", []))
        self.assertEqual(header["alg"], "RS256")
        self.assertEqual(header["kid"], kid_from_public_key(self.public_key))
        self.assertEqual(len(base64.urlsafe_b64decode(header["kid"] + "=")), 32)

    def test_every_token_has_its_own_id(self):
        ids = {self.decode(sign_token("alice", []))["jti"] for _ in range(3)}
        self.assertEqual(len(ids), 3)

    def test_internal_token_grants_exactly_what_is_asked_for(self):
        token = internal_token(["repository:alice/app:pull,delete", "repository:nginx:pull"])
        self.assertIsInstance(token, str)
        claims = self.decode(token)
        self.assertEqual(claims["sub"], "app-internal")
        self.assertEqual(
            claims["access"],
            [
                {"type": "repository", "name": "alice/app", "actions": ["pull", "delete"]},
                {"type": "repository", "name": "nginx", "actions": ["pull"]},
            ],
        )

    @override_settings(REGISTRY_KEY_DIR="/nonexistent")
    def test_missing_key_names_the_command_that_creates_it(self):
        with self.assertRaisesMessage(ImproperlyConfigured, "generate_registry_keys"):
            sign_token("alice", [])
