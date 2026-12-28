"""REG-01 spike: a throw-away token endpoint and event listener for a real Distribution registry.

Runs inside docker-compose.yml of this folder, never in the product. The findings are in docs/REGISTRY.md.
"""
import base64
import datetime as dt
import hashlib
import json
import os
import pathlib
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import jwt
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa

USERS = {"alice": "alice-pass", "bob": "bob-pass", "admin": "admin-pass", "app": "app-pass"}
# "app" stands for the internal token of the product, the only one that may delete.
# repository -> user -> actions, "*" is everybody including anonymous
GRANTS = {
    "alice/app": {"*": ["pull"], "alice": ["pull", "push"], "app": ["pull", "delete"]},
    "alice/private": {"alice": ["pull", "push"]},
    "official": {"*": ["pull"], "admin": ["pull", "push"]},
}
SERVICE, ISSUER = os.environ["REGISTRY_TOKEN_SERVICE"], os.environ["REGISTRY_TOKEN_ISSUER"]
EVENTS_TOKEN = os.environ["REGISTRY_EVENTS_TOKEN"]

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def write_certificate():
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, ISSUER)])
    now = dt.datetime.now(dt.timezone.utc)
    cert = (
        x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(KEY.public_key())
        .serial_number(x509.random_serial_number()).not_valid_before(now - dt.timedelta(days=1))
        .not_valid_after(now + dt.timedelta(days=365)).sign(KEY, hashes.SHA256())
    )
    pathlib.Path("/keys/registry.crt").write_bytes(cert.public_bytes(serialization.Encoding.PEM))


def key_id():
    """RFC 7638 thumbprint of the public key, as registry v3 computes it from the certificate."""
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key()))
    members = json.dumps({name: jwk[name] for name in ("e", "kty", "n")}, separators=(",", ":"), sort_keys=True)
    return base64.urlsafe_b64encode(hashlib.sha256(members.encode()).digest()).rstrip(b"=").decode()


def make_token(user, scopes):
    access = []
    for scope in scopes:
        kind, _, rest = scope.partition(":")
        name, _, wanted = rest.rpartition(":")
        grants = GRANTS.get(name, {}) if kind == "repository" else {}
        allowed = set(grants.get("*", [])) | set(grants.get(user, []))
        access.append({"type": kind, "name": name, "actions": [a for a in wanted.split(",") if a in allowed]})
    now = int(time.time())
    claims = {"iss": ISSUER, "sub": user, "aud": SERVICE, "iat": now, "nbf": now - 10, "exp": now + 300,
              "jti": str(uuid.uuid4()), "access": access}
    return jwt.encode(claims, KEY, algorithm="RS256", headers={"kid": key_id()})


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def answer_token(self, params, user, password):
        scopes = [s for value in params.get("scope", []) for s in value.split()]
        print("TOKEN", self.command, "user=%r" % user, "scopes=%s" % scopes,
              "grant=%s" % params.get("grant_type"), "agent=%s" % self.headers.get("User-Agent"))
        if user and USERS.get(user) != password:
            return self.reply(401, {"details": "Wrong username or password (spike)."})
        token = make_token(user, scopes)
        return self.reply(200, {"token": token, "access_token": token, "expires_in": 300})

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/health/":
            return self.reply(200, {"status": "ok"})
        if url.path != "/registry/token/":
            return self.reply(404, {})
        user = password = ""
        header = self.headers.get("Authorization", "")
        if header.startswith("Basic "):
            user, _, password = base64.b64decode(header[6:]).decode().partition(":")
        return self.answer_token(parse_qs(url.query), user, password)

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        path = urlsplit(self.path).path
        if path == "/registry/token/":
            params = parse_qs(body.decode())
            return self.answer_token(params, params.get("username", [""])[0], params.get("password", [""])[0])
        if path != "/registry/events/":
            return self.reply(404, {})
        if self.headers.get("Authorization") != f"Bearer {EVENTS_TOKEN}":
            return self.reply(401, {})
        for event in json.loads(body)["events"]:
            target = event["target"]
            print("EVENT", event["action"], target.get("repository"), target.get("tag"), target.get("mediaType"))
            file = pathlib.Path("/captured") / f"{time.time_ns()}-{event['action']}.json"
            file.write_text(json.dumps({"events": [event]}, indent=2) + "\n")
        return self.reply(200, {})


if __name__ == "__main__":
    write_certificate()
    ThreadingHTTPServer(("", 8000), Handler).serve_forever()
