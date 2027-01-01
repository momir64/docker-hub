from django.test import SimpleTestCase, override_settings

from apps.accounts.tests.factories import UserFactory
from apps.repositories.commands import docker_commands
from apps.repositories.tests.factories import RepositoryFactory


@override_settings(REGISTRY_PUBLIC_HOST="hub.example.com:8080")
class DockerCommandsTests(SimpleTestCase):
    def commands(self, repo):
        return [command for _, command in docker_commands(repo)]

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
        commands = [command for _, command in docker_commands(repo, "v2")]
        self.assertEqual(
            commands[2:],
            ["docker push hub.example.com:8080/nginx:latest", "docker pull hub.example.com:8080/nginx:v2"],
        )

    def test_official_repository_has_no_owner_in_the_path(self):
        repo = RepositoryFactory.build(official=True, name="nginx")
        self.assertIn("docker pull hub.example.com:8080/nginx:latest", self.commands(repo))
