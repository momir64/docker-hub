import base64
from datetime import datetime

import jwt
from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.test import Client, TestCase

from apps.accounts.tests.factories import PASSWORD, UserFactory
from apps.organizations.tests.factories import (
    MembershipFactory,
    OrganizationFactory,
    TeamFactory,
    TeamMembershipFactory,
)
from apps.registry.tests.keys import TemporaryKeysMixin
from apps.repositories.access import AccessLevel
from apps.repositories.tests.factories import RepositoryFactory, TeamRepositoryPermissionFactory

URL = "/registry/token/"
LOGGER = "apps.registry.views.token"
NOTHING, PULL, BOTH = [], ["pull"], ["pull", "push"]


def basic(username, password=PASSWORD):
    return "Basic " + base64.b64encode(f"{username}:{password}".encode()).decode()


class TokenTestCase(TemporaryKeysMixin, TestCase):
    def setUp(self):
        # The Docker client has no CSRF token.
        self.client = Client(enforce_csrf_checks=True)

    def get(self, username=None, *scopes, password=PASSWORD, **params):
        headers = {"Authorization": basic(username, password)} if username else {}
        return self.client.get(URL, {"service": "dockerhub-registry", "scope": scopes, **params}, headers=headers)

    def post(self, username, *scopes, password=PASSWORD, **params):
        data = {"grant_type": "password", "username": username, "password": password, "scope": " ".join(scopes)}
        return self.client.post(URL, {"service": "dockerhub-registry", **data, **params})

    def claims(self, response):
        self.assertEqual(response.status_code, 200)
        return jwt.decode(
            response.json()["token"],
            self.public_key,
            algorithms=["RS256"],
            audience=settings.REGISTRY_TOKEN_SERVICE,
            issuer=settings.REGISTRY_TOKEN_ISSUER,
        )

    def actions(self, response):
        return [entry["actions"] for entry in self.claims(response)["access"]]

    def assert_denied(self, response, reason):
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"details": reason})


class AccessTests(TokenTestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = UserFactory(username="alice")
        cls.organization = OrganizationFactory(namespace="acme")
        cls.users = {
            "anonymous": AnonymousUser(),
            "stranger": UserFactory(),
            "owner": cls.owner,
            "org_owner": cls.organization.owner,
            "member": MembershipFactory(organization=cls.organization).user,
            "admin": UserFactory(admin=True),
            "super_admin": UserFactory(super_admin=True),
        }
        repos = {
            "alice/open": RepositoryFactory(owner_user=cls.owner, name="open"),
            "alice/closed": RepositoryFactory(owner_user=cls.owner, name="closed", private=True),
            "acme/open": RepositoryFactory(organization=True, owner_org=cls.organization, name="open"),
            "acme/closed": RepositoryFactory(
                organization=True, owner_org=cls.organization, name="closed", private=True
            ),
            "nginx": RepositoryFactory(official=True, name="nginx"),
            "hidden": RepositoryFactory(official=True, name="hidden", private=True),
        }
        for level in (AccessLevel.READ, AccessLevel.WRITE):
            team = TeamFactory(organization=cls.organization)
            for path in ("acme/open", "acme/closed"):
                TeamRepositoryPermissionFactory(team=team, repository=repos[path], access=level)
            cls.users[f"team_{level.name.lower()}"] = TeamMembershipFactory(team=team).user

    def test_matrix(self):
        paths = ("alice/open", "alice/closed", "acme/open", "acme/closed", "nginx", "hidden", "alice/new", "acme/new")
        matrix = {
            "anonymous": (PULL, NOTHING, PULL, NOTHING, PULL, NOTHING, NOTHING, NOTHING),
            "stranger": (PULL, NOTHING, PULL, NOTHING, PULL, NOTHING, NOTHING, NOTHING),
            "owner": (BOTH, BOTH, PULL, NOTHING, PULL, NOTHING, BOTH, NOTHING),
            "org_owner": (PULL, NOTHING, BOTH, BOTH, PULL, NOTHING, NOTHING, BOTH),
            "member": (PULL, NOTHING, PULL, NOTHING, PULL, NOTHING, NOTHING, BOTH),
            "team_read": (PULL, NOTHING, PULL, PULL, PULL, NOTHING, NOTHING, BOTH),
            "team_write": (PULL, NOTHING, BOTH, BOTH, PULL, NOTHING, NOTHING, BOTH),
            "admin": (PULL, NOTHING, PULL, NOTHING, BOTH, BOTH, NOTHING, NOTHING),
            "super_admin": (PULL, NOTHING, PULL, NOTHING, BOTH, BOTH, NOTHING, NOTHING),
        }
        self.assertEqual(set(matrix), set(self.users))
        scopes = [f"repository:{path}:pull,push" for path in paths]
        for name, expected in matrix.items():
            username = self.users[name].get_username()
            responses = {"GET": self.get(username, *scopes)}
            if username:
                responses["POST"] = self.post(username, *scopes)
            for method, response in responses.items():
                claims = self.claims(response)
                self.assertEqual(claims["sub"], username)
                self.assertEqual([entry["name"] for entry in claims["access"]], list(paths))
                for path, entry, actions in zip(paths, claims["access"], expected, strict=True):
                    with self.subTest(user=name, method=method, repo=path):
                        self.assertEqual(entry, {"type": "repository", "name": path, "actions": actions})

    def test_delete_and_catalog_are_never_granted(self):
        response = self.get(
            "alice", "repository:alice/open:pull,push,delete", "repository:alice/open:*", "registry:catalog:*"
        )
        self.assertEqual(self.actions(response), [BOTH, NOTHING, NOTHING])

    def test_malformed_scopes_are_ignored(self):
        response = self.get("alice", "", "nonsense", "repository:alice/open", "repository:alice/open:pull")
        self.assertEqual(self.actions(response), [PULL])

    def test_names_no_repository_can_have(self):
        for path in ("a/b/c", "alice/ope\0n", "ALICE/open", "library/nginx"):
            with self.subTest(path=path):
                self.assertEqual(self.actions(self.get("alice", f"repository:{path}:pull,push")), [NOTHING])

    def test_browser_session_gives_no_rights(self):
        self.client.force_login(self.owner)
        response = self.get(None, "repository:alice/closed:pull")
        self.assertEqual(self.claims(response)["sub"], "")
        self.assertEqual(self.actions(response), [NOTHING])

    def test_logs_what_was_granted_and_what_was_not(self):
        with self.assertLogs(LOGGER, level="INFO") as logs:
            self.get("alice", "repository:acme/open:pull,push", "repository:acme/closed:pull")
        self.assertEqual(
            [(r.levelname, r.getMessage(), r.user, r.repo, r.actions) for r in logs.records],
            [
                ("WARNING", "Registry access denied", "alice", "acme/open", "push"),
                ("WARNING", "Registry access denied", "alice", "acme/closed", "pull"),
                ("INFO", "Registry token issued", "alice", "acme/open", "pull"),
            ],
        )

    def test_long_names_and_actions_are_cut_in_the_log(self):
        with self.assertLogs(LOGGER, level="INFO") as logs:
            self.post("alice", f"repository:{'a' * 1000}:{'b' * 1000}")
        self.assertEqual([(r.repo, r.actions) for r in logs.records], [("a" * 254, "b" * 254)])


class LoginTests(TokenTestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = UserFactory(username="alice", email="alice@example.com")
        cls.fresh_admin = UserFactory(username="fresh", admin=True, must_change_password=True)

    def test_login_without_scope(self):
        with self.assertLogs(LOGGER, level="INFO") as logs:
            claims = self.claims(self.get("alice", account="alice", client_id="docker", offline_token="true"))
        self.assertEqual((claims["sub"], claims["access"]), ("alice", []))
        self.assertEqual([(r.getMessage(), r.user) for r in logs.records], [("Registry token issued", "alice")])

    def test_login_with_the_email(self):
        for response in (self.get("Alice@example.com"), self.post("Alice@example.com")):
            self.assertEqual(self.claims(response)["sub"], "alice")

    def test_without_credentials_the_token_is_anonymous(self):
        claims = self.claims(self.get())
        self.assertEqual((claims["sub"], claims["access"]), ("", []))

    def test_both_flows_answer_the_same_fields(self):
        for response in (self.get("alice"), self.post("alice", client_id="docker", access_type="offline")):
            body = response.json()
            self.assertEqual(set(body), {"token", "access_token", "expires_in", "issued_at"})
            self.assertEqual(body["token"], body["access_token"])
            self.assertEqual(body["expires_in"], 300)
            issued_at = datetime.fromisoformat(body["issued_at"]).timestamp()
            self.assertAlmostEqual(issued_at, self.claims(response)["iat"], delta=1)
            self.assertIn("no-store", response["Cache-Control"])

    def test_wrong_credentials(self):
        reason = "Wrong username, email or password."
        for response in (
            self.get("alice", password="wrong"),
            self.get("nobody"),
            self.get("alice\0"),
            self.post("alice", password="wrong"),
            self.post("nobody"),
            self.post("alice\0"),
            self.post(""),
        ):
            self.assert_denied(response, reason)

    def test_other_grant_types(self):
        for response in (self.post("alice", grant_type="refresh_token"), self.client.post(URL)):
            self.assertEqual(response.status_code, 400)
            self.assertEqual(
                response.json(),
                {"error": "unsupported_grant_type", "details": "Only the password grant is supported."},
            )

    def test_malformed_authorization_header(self):
        no_colon = "Basic " + base64.b64encode(b"alice").decode()
        not_utf8 = "Basic " + base64.b64encode(b"\xff:\xff").decode()
        for header in ("", "Basic", "Basic %%%", "Basic \xe9", no_colon, not_utf8, "Bearer abc"):
            with self.subTest(header=header):
                response = self.client.get(URL, headers={"Authorization": header})
                self.assert_denied(response, "Wrong username, email or password.")

    def test_password_with_colons_and_other_letters(self):
        self.alice.set_password("pass:wörd:š")
        self.alice.save()
        self.claims(self.get("alice", password="pass:wörd:š"))
        self.claims(self.post("alice", password="pass:wörd:š"))

    def test_account_that_must_change_its_password(self):
        reason = "Sign in to the website and change your password first."
        self.assert_denied(self.get("fresh"), reason)
        self.assert_denied(self.post("fresh"), reason)
        self.assert_denied(self.get("fresh", password="wrong"), "Wrong username, email or password.")

    def test_denied_login_is_logged_without_the_password(self):
        with self.assertLogs(LOGGER, level="INFO") as logs:
            self.get("alice", password="my-wrong-secret")
            self.post("fresh@example.com")
        self.assertEqual(
            [(r.levelname, r.getMessage(), r.user, r.reason) for r in logs.records],
            [
                ("WARNING", "Registry token denied", "alice", "Wrong username, email or password."),
                ("WARNING", "Registry token denied", "fresh", "Sign in to the website and change your password first."),
            ],
        )
        self.assertNotIn("my-wrong-secret", str([vars(record) for record in logs.records]))

    def test_other_methods(self):
        for method in (self.client.put, self.client.delete):
            self.assertEqual(method(URL).status_code, 405)
