from django.test import SimpleTestCase, override_settings

from apps.accounts.tests.factories import UserFactory
from apps.repositories.commands import docker_commands
from apps.repositories.enums import AccessLevel
from apps.repositories.tests.factories import RepositoryFactory


@override_settings(REGISTRY_PUBLIC_HOST="hub.example.com:8080")
class DockerCommandsTests(SimpleTestCase):
    def commands(self, repo, access=AccessLevel.WRITE):
        return [command for _, command in docker_commands(repo, access)]

    def test_commands_contain_the_public_host_and_the_path(self):
        owner = UserFactory.build(pk=1, username="alice")
        self.assertEqual(
            self.commands(RepositoryFactory.build(owner_user=owner, name="web")),
            [
                "docker login hub.example.com:8080",
                "docker tag local-image hub.example.com:8080/alice/web:latest",
                "docker push hub.example.com:8080/alice/web:latest",
                "docker pull hub.example.com:8080/alice/web:latest",
            ],
        )

    def test_only_the_pull_command_uses_the_given_tag(self):
        repo = RepositoryFactory.build(official=True, name="nginx")
        commands = [command for _, command in docker_commands(repo, AccessLevel.WRITE, "v2")]
        self.assertEqual(
            commands[2:],
            ["docker push hub.example.com:8080/nginx:latest", "docker pull hub.example.com:8080/nginx:v2"],
        )

    def test_official_repository_has_no_owner_in_the_path(self):
        repo = RepositoryFactory.build(official=True, name="nginx")
        self.assertIn("docker pull hub.example.com:8080/nginx:latest", self.commands(repo))

    def test_only_the_commands_that_work_with_the_access(self):
        everything = ["Log in", "Tag a local image", "Push", "Pull"]
        cases = (
            (AccessLevel.READ, False, ["Pull"]),
            (AccessLevel.READ, True, ["Log in", "Pull"]),
            (AccessLevel.WRITE, False, everything),
            (AccessLevel.WRITE, True, everything),
            (AccessLevel.ADMIN, False, everything),
        )
        for access, private, expected in cases:
            with self.subTest(access=access.name, private=private):
                repo = RepositoryFactory.build(official=True, name="nginx", private=private)
                self.assertEqual([label for label, _ in docker_commands(repo, access)], expected)
