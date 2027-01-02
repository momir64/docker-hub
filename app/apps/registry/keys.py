import base64
import datetime as dt
import hashlib
import json
import os
import tempfile
from functools import lru_cache
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.core.exceptions import ImproperlyConfigured

PRIVATE_KEY_FILE = "auth.key"
CERTIFICATE_FILE = "auth.crt"
KEY_SIZE = 2048
CERTIFICATE_LIFETIME = dt.timedelta(days=3650)


def _base64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def kid_from_public_key(key):
    """RFC 7638 thumbprint, the registry computes the same value from the certificate."""
    numbers = key.public_numbers()
    jwk = {
        name: _base64url(value.to_bytes((value.bit_length() + 7) // 8, "big"))
        for name, value in (("e", numbers.e), ("n", numbers.n))
    }
    canonical = json.dumps({**jwk, "kty": "RSA"}, sort_keys=True, separators=(",", ":"))
    return _base64url(hashlib.sha256(canonical.encode("ascii")).digest())


def _self_signed_certificate(key, issuer):
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, issuer)])
    now = dt.datetime.now(dt.UTC)
    return (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now)
        .not_valid_after(now + CERTIFICATE_LIFETIME)
        .sign(key, hashes.SHA256())
    )


def _write_file(path, content, mode):
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}-")
    try:
        with os.fdopen(descriptor, "wb") as file:
            file.write(content)
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


def create_missing_keys(directory, issuer):
    """Writes the key pair and returns True, or returns False when both files already exist."""
    directory = Path(directory)
    key_path, certificate_path = directory / PRIVATE_KEY_FILE, directory / CERTIFICATE_FILE
    if key_path.exists() and certificate_path.exists():
        return False

    key = rsa.generate_private_key(public_exponent=65537, key_size=KEY_SIZE)
    certificate = _self_signed_certificate(key, issuer)
    directory.mkdir(parents=True, exist_ok=True)
    # Without this, a stop between the two writes would leave a new key next to an old certificate.
    certificate_path.unlink(missing_ok=True)
    _write_file(
        key_path,
        key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        ),
        0o600,
    )
    _write_file(certificate_path, certificate.public_bytes(serialization.Encoding.PEM), 0o644)
    return True


def load_private_key(directory):
    path = Path(directory) / PRIVATE_KEY_FILE
    try:
        content = path.read_bytes()
    except FileNotFoundError as error:
        raise ImproperlyConfigured(f"{path} is missing, run: python manage.py generate_registry_keys") from error
    return _parse_private_key(content)


@lru_cache(maxsize=1)
def _parse_private_key(content):
    # Parsing takes longer than everything else in a registry call, and a sync makes a call for every tag.
    return serialization.load_pem_private_key(content, password=None)
