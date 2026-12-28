import logging
from datetime import timedelta
from hashlib import sha256
from itertools import cycle

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.core.namespaces import is_name_taken

logger = logging.getLogger(__name__)

PASSWORD = "123"
EMAIL_DOMAIN = "demo.test"
ADMIN = "demoadmin"

IMAGE = "application/vnd.docker.distribution.manifest.v2+json"
INDEX = "application/vnd.oci.image.index.v1+json"

FILLER_USERNAMES = (
    "emma filip goran hanna ivana jovan katja lazar milica nikola olga petar rastko "
    "sanja tamara uros vesna zoran andrej bojana dejan jelena marko nevena stefan"
).split()
FILLER_ORGANIZATIONS = (
    "bluefin cedarlabs driftwood emberworks glacier ironclad juniper kestrel lighthouse meridian "
    "nimbus northwind orchard pinecone quasar riverbend tundra vertex willow zephyr"
).split()
ACME_SERVICES = "auth billing docs gateway mailer metrics proxy scheduler search web worker".split()
OFFICIAL_IMAGES = "alpine busybox debian golang httpd mariadb mysql node openjdk postgres redis ubuntu".split()
KINDS = {
    "api": "REST API",
    "cli": "Command line tool",
    "site": "Static website",
    "worker": "Background worker",
    "app": "Web application",
}
POPULAR = ["nginx", "python", "redis", "postgres"]

USERS = {
    "demoadmin": {"first_name": "Dora", "last_name": "Admin", "bio": "Looks after the official images"},
    "alice": {
        "first_name": "Alice",
        "last_name": "Anders",
        "bio": "Builds the Acme platform",
        "verified_publisher": True,
    },
    "bobby": {"first_name": "Bobby", "last_name": "Brown", "bio": "Writes small tools", "sponsored_oss": True},
    "carla": {"first_name": "Carla", "last_name": "Costa", "bio": "Backend developer"},
    "dylan": {"first_name": "Dylan", "last_name": "Drake", "bio": "New here"},
}
FILLER_USERS = {username: {"first_name": username.capitalize()} for username in FILLER_USERNAMES}

ORGANIZATIONS = {
    "acme": {
        "owner": "alice",
        "members": ["bobby", "carla", *FILLER_USERNAMES[:12]],
        "description": "Services of the Acme team",
    },
    "globex": {"owner": "carla", "members": [], "description": "Open source at Globex", "sponsored_oss": True},
}
ORGANIZATIONS |= {
    name: {"owner": owner, "members": [], "description": f"The {name.capitalize()} team"}
    for name, owner in zip(FILLER_ORGANIZATIONS, FILLER_USERNAMES)
}

TEAMS = {
    "devs": {
        "organization": "acme",
        "description": "Build and push images",
        "members": ["bobby"],
        "grants": {"acme/api": "WRITE", "acme/secret": "WRITE"},
    },
    "readers": {
        "organization": "acme",
        "description": "Pull images",
        "members": ["carla"],
        "grants": {"acme/secret": "READ"},
    },
}

REPOSITORIES = {
    "alice/web": {
        "creator": "alice",
        "description": "Static website served by nginx",
        "images": [
            {"tags": ["latest", "2.0"], "megabytes": 48, "days_old": 2},
            {"tags": ["1.0"], "megabytes": 45, "days_old": 40},
        ],
    },
    "alice/notes": {
        "creator": "alice",
        "visibility": "PRIVATE",
        "description": "Notes service",
        "images": [{"tags": ["latest"], "megabytes": 120, "days_old": 5}],
    },
    "acme/api": {
        "creator": "carla",
        "description": "REST API of the Acme platform",
        "images": [
            {"tags": ["latest", "1.4"], "megabytes": 210, "days_old": 1},
            {"tags": ["1.3"], "megabytes": 205, "days_old": 12},
            {"tags": ["1.2"], "megabytes": 198, "days_old": 30},
        ],
    },
    "acme/secret": {
        "creator": "alice",
        "visibility": "PRIVATE",
        "description": "Billing worker",
        "images": [{"tags": ["latest"], "megabytes": 310, "days_old": 3}],
    },
    "globex/site": {
        "creator": "carla",
        "description": "Public website of Globex",
        "images": [{"tags": ["latest"], "megabytes": 52, "days_old": 9}],
    },
    "bobby/tools": {"creator": "bobby", "description": "Small command line tools", "images": []},
    "nginx": {
        "creator": ADMIN,
        "description": "Official build of the nginx web server",
        "media_type": INDEX,
        "images": [
            {"tags": ["latest", "1.31"], "megabytes": 62, "days_old": 4},
            {"tags": ["stable", "1.30"], "megabytes": 61, "days_old": 20},
        ],
    },
    "python": {
        "creator": ADMIN,
        "description": "Official build of the Python interpreter",
        "media_type": INDEX,
        "images": [
            {"tags": ["latest", "3.15"], "megabytes": 48, "days_old": 6},
            {"tags": ["3.14"], "megabytes": 46, "days_old": 60},
            {"tags": ["3.13"], "megabytes": 45, "days_old": 150},
        ],
    },
    "hardened": {
        "creator": ADMIN,
        "visibility": "PRIVATE",
        "description": "Hardened base image, not released",
        "images": [{"tags": ["latest"], "megabytes": 33, "days_old": 8}],
    },
}


def releases(number):
    size = 20 + number * 37 % 400
    age = 10 + number * 7 % 80
    return [
        {"tags": ["latest", "2"], "megabytes": size, "days_old": age},
        {"tags": ["1"], "megabytes": size - 5, "days_old": age + 60},
    ]


def filler_repositories():
    repositories = {}
    for number, name in enumerate(ACME_SERVICES):
        repositories[f"acme/{name}"] = {
            "creator": "alice",
            "visibility": "PRIVATE" if number % 2 else "PUBLIC",
            "description": f"Acme {name} service",
            "images": releases(number),
        }
    repositories["acme/builds"] = {
        "creator": "alice",
        "description": "Nightly builds of the Acme platform",
        "images": [
            {"tags": [f"build-{number}"], "megabytes": 180 + number % 9, "days_old": 51 - number}
            for number in range(1, 41)
        ],
    }
    for number, name in enumerate(OFFICIAL_IMAGES):
        repositories[name] = {
            "creator": ADMIN,
            "description": f"Official build of {name}",
            "media_type": INDEX,
            "images": releases(number + 20),
        }
    owners = [*zip(FILLER_USERNAMES, FILLER_USERNAMES), *zip(FILLER_ORGANIZATIONS, FILLER_USERNAMES)]
    for number, ((owner, creator), kind) in enumerate(zip(owners, cycle(KINDS))):
        repositories[f"{owner}/{kind}"] = {
            "creator": creator,
            "visibility": "PRIVATE" if number % 4 == 3 else "PUBLIC",
            "description": f"{KINDS[kind]} by {owner.capitalize()}",
            "images": releases(number + 40)[:1],
        }
    return repositories


REPOSITORIES |= filler_repositories()

STARS = {
    "alice": ["nginx", "python"],
    "bobby": ["nginx", "alice/web"],
    "carla": ["nginx"],
    "dylan": ["python", "acme/api"],
}
STARS |= {username: POPULAR[: 1 + number % 4] for number, username in enumerate(FILLER_USERNAMES)}

WHAT_TO_TRY = {
    "demoadmin": "admin: official repositories, the private one is hardened",
    "alice": "owner of acme, acme/builds has many tags, verified publisher",
    "bobby": "WRITE on acme/secret through devs, sponsored OSS",
    "carla": "ADMIN on acme/api as its creator, READ on acme/secret through readers, owns globex",
    "dylan": "in no organization, sees only public repositories",
}


def email_of(username):
    return f"{username}@{EMAIL_DOMAIN}"


def name_taken(name):
    return CommandError(f"'{name}' is already used by something that is not demo data.")


def require_free_name(name):
    if is_name_taken(name):
        raise name_taken(name)


def is_demo_account(user):
    return user.email == email_of(user.username) or user.check_password(PASSWORD)


def load_users():
    user_model = apps.get_model("accounts.User")
    users = {}
    for username, fields in (USERS | FILLER_USERS).items():
        password = PASSWORD if username in USERS else None
        user = user_model.objects.filter(username=username).first()
        if user is None:
            require_free_name(username)
            if user_model.objects.filter(email=email_of(username)).exists():
                raise name_taken(email_of(username))
            create = user_model.objects.create_admin if username == ADMIN else user_model.objects.create_user
            user = create(username, email_of(username), password, must_change_password=False, **fields)
        elif not is_demo_account(user):
            raise name_taken(username)
        elif password and not user.check_password(password):
            user.set_password(password)
            user.save(update_fields=["password"])
        users[username] = user
    return users


def load_organizations(users):
    organization_model = apps.get_model("organizations.Organization")
    membership_model = apps.get_model("organizations.Membership")
    organizations = {}
    for name, fields in ORGANIZATIONS.items():
        owner = users[fields["owner"]]
        organization = organization_model.objects.filter(name=name).first()
        if organization is None:
            require_free_name(name)
            organization = organization_model.objects.create_with_owner(
                owner=owner,
                name=name,
                description=fields["description"],
                sponsored_oss=fields.get("sponsored_oss", False),
            )
        elif organization.owner_id != owner.pk:
            raise name_taken(name)
        for member in fields["members"]:
            membership_model.objects.get_or_create(organization=organization, user=users[member])
        organizations[name] = organization
    return organizations


def load_tags(repository, path, images, media_type):
    tag_model = apps.get_model("repositories.Tag")
    now = timezone.now()
    for image in images:
        digest = sha256(f"{path}:{image['tags'][0]}".encode()).hexdigest()
        for tag in image["tags"]:
            tag_model.objects.get_or_create(
                repository=repository,
                name=tag,
                defaults={
                    "digest": f"sha256:{digest}",
                    "size_bytes": image["megabytes"] * 1_000_000,
                    "media_type": media_type,
                    "pushed_at": now - timedelta(days=image["days_old"]),
                },
            )


def load_repositories(users, organizations):
    repository_model = apps.get_model("repositories.Repository")
    repositories = {}
    for path, fields in REPOSITORIES.items():
        owner, _, name = path.rpartition("/")
        creator = users[fields["creator"]]
        lookup = {
            "name": name,
            "owner_user": users.get(owner),
            "owner_org": organizations.get(owner),
            "is_official": not owner,
        }
        repository = repository_model.objects.filter(**lookup).first()
        created = repository is None
        if created:
            if not owner:
                require_free_name(name)
            repository = repository_model.objects.create(
                **lookup,
                visibility=fields.get("visibility", "PUBLIC"),
                description=fields["description"],
                created_by=creator,
            )
        elif not owner and repository.created_by_id != creator.pk:
            raise name_taken(name)
        load_tags(repository, path, fields["images"], fields.get("media_type", IMAGE))
        if created and fields["images"]:
            last_push = timezone.now() - timedelta(days=min(image["days_old"] for image in fields["images"]))
            repository_model.objects.filter(pk=repository.pk).update(updated_at=last_push)
        repositories[path] = repository
    return repositories


def load_teams(users, organizations, repositories):
    team_model = apps.get_model("organizations.Team")
    team_membership_model = apps.get_model("organizations.TeamMembership")
    permission_model = apps.get_model("repositories.TeamRepositoryPermission")
    levels = {level.name: level for level, _ in permission_model.access.field.choices}
    for name, fields in TEAMS.items():
        team, _ = team_model.objects.get_or_create(
            organization=organizations[fields["organization"]],
            name=name,
            defaults={"description": fields["description"]},
        )
        for member in fields["members"]:
            team_membership_model.objects.get_or_create(team=team, user=users[member])
        for path, level in fields["grants"].items():
            permission_model.objects.get_or_create(
                team=team, repository=repositories[path], defaults={"access": levels[level]}
            )


def load_stars(users, repositories):
    star_model = apps.get_model("repositories.Star")
    for username, paths in STARS.items():
        for path in paths:
            star_model.objects.get_or_create(user=users[username], repository=repositories[path])


@transaction.atomic
def load_demo_data():
    users = load_users()
    organizations = load_organizations(users)
    repositories = load_repositories(users, organizations)
    load_teams(users, organizations, repositories)
    load_stars(users, repositories)


@transaction.atomic
def remove_demo_data():
    user_model = apps.get_model("accounts.User")
    namesakes = user_model.objects.filter(username__in=USERS | FILLER_USERS)
    users = user_model.objects.filter(pk__in=[user.pk for user in namesakes if is_demo_account(user)])
    apps.get_model("repositories.Repository").objects.filter(is_official=True, created_by__in=users).delete()
    apps.get_model("organizations.Organization").objects.filter(owner__in=users).delete()
    users.delete()
    return sorted(namesakes.values_list("username", flat=True))


class Command(BaseCommand):
    help = "Load repeatable demo data for manual testing and the defense. The demo accounts share one password."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="remove the demo accounts, everything they own and the demo official repositories",
        )

    def handle(self, *args, **options):
        if options["reset"]:
            kept = remove_demo_data()
            logger.info("Demo data removed")
            self.stdout.write("Demo data removed.")
            for username in kept:
                warning = f"'{username}' was kept, it has neither the demo email nor the demo password."
                self.stdout.write(self.style.WARNING(warning))
            return

        load_demo_data()
        logger.info("Demo data loaded")
        self.stdout.write(f"{'Account':<11}{'Password':<10}What to try")
        for username, hint in WHAT_TO_TRY.items():
            self.stdout.write(f"{username:<11}{PASSWORD:<10}{hint}")
        self.stdout.write(f"{len(FILLER_USERS)} more accounts fill the lists, they cannot sign in.")
        self.stdout.write("The tags were made without a push, sync_registry removes them.")
