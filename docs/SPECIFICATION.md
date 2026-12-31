# DockerHub - Project Specification

Project name: `dockerhub` (used for the Docker image and `APP_NAME`; change it in one place: `APP_NAME` in `.env.example` and the CD workflow).
Companion files: [STRUCTURE.md](STRUCTURE.md) (project tree, layers, where code goes) and [FRONTEND.md](FRONTEND.md) (every page, dialog and component). The tasks are the GitHub issues.
Requirement IDs look like `FR-AUTH-3` (functional) and `NFR-3` (non-functional). Requirement IDs are `FR-<AREA>-<n>` with the areas CORE, SET, AUTH, ADM, EXP, REPO, ORG, OFF, STAR, REG, ANA (section 5). Task IDs are `<PREFIX>-<NN>` (`ACC-01`), the prefix is the area of the work (ACC accounts, ORG organizations, REP repositories, STAR stars, REG registry, EXP explore, ANA analytics, LOG logging, UI user interface, DEMO demo data, INF infrastructure and pipelines, SKL GitHub setup and skeleton, DOC documentation, TST final quality pass), both kinds are referenced by tests and pull requests.

---

## 1. Goal

A simplified Docker Hub. Users register, create public/private image repositories (personal or owned by an organization),
push and pull images with the real `docker` CLI to our own registry, manage tags, organizations and teams.
Admins manage official repositories, badges and analyze system logs.

Defense: all containers must run on one laptop through one `docker-compose.yml`.

---

## 2. Key decisions

| Topic               | Decision                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| ------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Language, framework | Python 3.12, Django 5.2 LTS, server-rendered templates. HTMX only for small partial updates (optional, pages must work without JS). No SPA.                                                                                                                                                                                                                                                                                                                                                  |
| Database            | PostgreSQL 18 in containers. SQLite for tests.                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| Env switch          | `UKS_TEST_DB=ON` (default outside compose) means SQLite, local-memory cache, mock registry client, fake Elasticsearch client. `OFF` means PostgreSQL, Redis, real registry and Elasticsearch. Same variable name as the course example.                                                                                                                                                                                                                                                      |
| Cache               | Redis 8 through `django-redis` (cache and `cached_db` sessions).                                                                                                                                                                                                                                                                                                                                                                                                                             |
| Registry            | Distribution `registry:3.1.5` (pinned), filesystem storage, delete enabled, **token auth served by Django**, push notifications to Django. Docker CLI is the only client.                                                                                                                                                                                                                                                                                                                    |
| Logs and analytics  | JSON log files, our own `ship_logs` command running as a sidecar container (same image as `app`), Elasticsearch 9.6 single node, Analytics UI for admins. Filebeat was considered (see 7.1).                                                                                                                                                                                                                                                                                                 |
| Reverse proxy       | Nginx, the only container with a published port (`HTTP_PORT`, default 8080), reachable only from the same machine unless `HTTP_BIND` says otherwise.                                                                                                                                                                                                                                                                                                                                         |
| CI/CD               | GitHub Actions. App image is published to Docker Hub.                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| UI                  | Bootstrap 5 in dark mode with a Material look and Docker blue, `django-crispy-forms` + `crispy-bootstrap5`, Material Symbols icons, shared template components (section 9). All templates, CSS and JavaScript live in `app/frontend/`, grouped by feature with a `common/` folder, subpages and dialogs inside the page they belong to, plain CSS and JavaScript, no Node and no build step (FRONTEND.md). The layout is a fixed left sidebar and the page content, no header and no footer. |
| Auth                | Own registration only. Google/OAuth login is out of scope.                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| UI language         | English.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| Branch names        | `feature/<id>-<slug>`, `bugfix/<id>-<slug>` (slash style).                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| Branch model        | `main` = releases only, `develop` = integration and GitHub default branch.                                                                                                                                                                                                                                                                                                                                                                                                                   |
| Roles               | One enum field `User.role` (`SUPER_ADMIN`, `ADMIN`, `USER`), no separate role booleans. The user model extends `AbstractBaseUser`, so Django's `is_staff`, `is_superuser`, groups and permissions do not exist. Anonymous visitors are not stored.                                                                                                                                                                                                                                           |
| Name space          | Users, organizations and official repositories share one global name space (see 4.2).                                                                                                                                                                                                                                                                                                                                                                                                        |
| Out of scope        | Email verification, password reset, OAuth, pull counts, user-defined webhooks, vulnerability scanning, frontend tests, removing or disabling users and admins, changing roles, TLS, the Django admin site, repository README (full description), OS/architecture details of tags, personal access tokens (`docker login` uses the account password), transferring ownership of an organization, tooling around registry garbage collection, automated end-to-end tests.                      |

---

## 3. Architecture

### 3.1 Containers (7, one compose file)

| Service         | Image                       | Role                                                                                     | Networks              | Persistent data                                                          |
| --------------- | --------------------------- | ---------------------------------------------------------------------------------------- | --------------------- | ------------------------------------------------------------------------ |
| `nginx`         | `nginx:1.30-alpine`         | Reverse proxy, static and media files. Routes `/v2/` to registry, everything else to app | `frontend`            | mounts `static` and `media` read-only                                    |
| `app`           | built from `app/Dockerfile` | Django + gunicorn                                                                        | `frontend`, `backend` | volumes `static`, `media`, `app_logs`, `registry_keys`, bind `./secrets` |
| `db`            | `postgres:18-alpine`        | Main database                                                                            | `backend`             | `pg_data`                                                                |
| `cache`         | `redis:8-alpine`            | Cache and sessions                                                                       | `backend`             | none (LRU, 128 MB)                                                       |
| `registry`      | `registry:3.1.5`            | Image storage (Distribution)                                                             | `frontend`            | `registry_data`, `registry_keys` (read-only certificate)                 |
| `elasticsearch` | `elasticsearch:9.6.x`       | Log search. Single node, security off, port not published, heap 512 MB                   | `backend`             | `es_data`                                                                |
| `log-shipper`   | same image as `app`         | `manage.py ship_logs --interval 5`                                                       | `backend`             | reads `app_logs` read-only                                               |

- Startup order uses healthchecks and `depends_on: condition: service_healthy`. The app entrypoint waits for `db`, then runs `migrate`, `collectstatic`, `generate_registry_keys`, `setup_super_admin`, then gunicorn (idempotent, safe on every restart).
- `registry` starts after `app` is healthy because it reads the signing certificate only at start.
- One command for everything: `cp .env.example .env && docker compose up --build`.
- The entrypoint runs the init steps only when the container command is gunicorn. `log-shipper` has its own command, waits for `app` to be healthy (the tables exist) and disables the image healthcheck.
- The image runs as a non-root user and defaults to `UKS_TEST_DB=OFF`. Static files are published under hashed names (`ManifestStaticFilesStorage`), so nginx may cache them for long. A file that a stylesheet or script refers to, a source map included, must exist, otherwise the start fails.
- `app` has both `build:` and `image: ${APP_IMAGE:-<dockerhub-user>/${APP_NAME}:latest}`, so `docker compose pull && docker compose up` can run the image published by CD.
- `backend` is an internal network: containers that are only on it cannot reach anything outside the stack. The two-machine fallback of 14.1 has to switch that off.
- `app` looks names up with a one-second timeout and a single attempt (`dns_opt`), which keeps the delay caused by a stopped Redis to a few seconds per request.
- Nginx sets `X-Real-IP` and `X-Forwarded-For`, the app takes the client IP only from them. Only plain HTTP on `localhost` is in scope, no TLS.
- `.gitattributes` forces LF line endings for all text files, the same as `.editorconfig`. Windows checkouts would otherwise break the entrypoint script.

### 3.2 Request flows

```
Browser      -> nginx -> app (Django) -> db / cache / registry (internal API) / elasticsearch
docker CLI   -> nginx /v2/ -> registry --(401 + realm)--> docker CLI -> nginx /registry/token/ -> app (issues JWT)
registry     --(push/delete notification)--> app /registry/events/ -> app syncs Tag rows from registry
log-shipper  -> reads app_logs/app.json.log -> elasticsearch
```

### 3.3 Configuration (environment variables only)

| Variable                                                                                   | Default                                                                   | Meaning                                                                  |
| ------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| `UKS_TEST_DB`                                                                              | `ON` locally, `OFF` in the image and in compose                           | Test or production wiring                                                |
| `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` | dev values (hosts include `localhost`, `127.0.0.1`, `app`)                | Django basics                                                            |
| `HTTP_PORT`                                                                                | `8080`                                                                    | Published nginx port                                                     |
| `HTTP_BIND`                                                                                | `127.0.0.1`                                                               | Address the port is published on, `0.0.0.0` for other machines           |
| `POSTGRES_DB/USER/PASSWORD/HOST/PORT`                                                      | `dockerhub` ...                                                           | Database                                                                 |
| `REDIS_URL`                                                                                | `redis://cache:6379/0`                                                    | Cache                                                                    |
| `ELASTICSEARCH_URL`, `ELASTICSEARCH_LOG_INDEX`                                             | `http://elasticsearch:9200`, `app-logs`                                   | Analytics                                                                |
| `LOG_DIR`                                                                                  | `./logs` (`/app/logs` in container)                                       | JSON log location                                                        |
| `SUPER_ADMIN_USERNAME/EMAIL/PASSWORD_FILE`                                                 | `superadmin`, `superadmin@example.com`, `secrets/superadmin_password.txt` | Setup                                                                    |
| `REGISTRY_URL`                                                                             | `http://registry:5000`                                                    | Internal registry address                                                |
| `REGISTRY_PUBLIC_HOST`                                                                     | `localhost:8080`                                                          | Host shown in `docker push` hints                                        |
| `REGISTRY_TOKEN_REALM`                                                                     | `http://localhost:8080/registry/token/`                                   | Must be reachable by the Docker daemon                                   |
| `REGISTRY_TOKEN_SERVICE`, `REGISTRY_TOKEN_ISSUER`                                          | `dockerhub-registry`, `dockerhub-issuer`                                  | Must match registry config                                               |
| `REGISTRY_KEY_DIR`                                                                         | `/app/registry_keys`                                                      | Signing key and certificate                                              |
| `REGISTRY_EVENTS_TOKEN`                                                                    | required in compose                                                       | Shared secret for notifications                                          |
| `APP_NAME`                                                                                 | `dockerhub`                                                               | Image name                                                               |
| `APP_IMAGE`                                                                                | unset                                                                     | Full image reference for Compose, replaces the one built from `APP_NAME` |

`.env`, `secrets/`, `logs/`, `registry_keys/`, `*.sqlite3` are git-ignored. `.env.example` is complete and committed.

### 3.4 Django apps and ownership

| App             | Responsibility                                                                                                                                                                                               | Models                                                  | Primary owner                |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------- | ---------------------------- |
| `app/config/`   | Django project: settings (`base`, `test`, `prod`), root urls, wsgi                                                                                                                                           | -                                                       | Student 3                    |
| `core`          | Health view, JSON logging and request logging middleware, cache helpers, name-space validator (Student 3). Base templates, `ui` template tags, dialogs, home, style guide and error pages (Student 1, UI-01) | -                                                       | Student 3, UI part Student 1 |
| `accounts`      | User, roles, setup command, auth, profile, admin and badge management                                                                                                                                        | `User`                                                  | Student 1                    |
| `organizations` | Organizations, members, teams, admin badge management for organizations                                                                                                                                      | `Organization`, `Membership`, `Team`, `TeamMembership`  | Student 1                    |
| `repositories`  | Repositories, tags, stars, official repos, access rules, services                                                                                                                                            | `Repository`, `Tag`, `Star`, `TeamRepositoryPermission` | Student 2                    |
| `registry`      | Registry client, token endpoint, events webhook, tag sync, key generation                                                                                                                                    | -                                                       | Student 2                    |
| `explore`       | Public search and relevance                                                                                                                                                                                  | -                                                       | Student 1                    |
| `analytics`     | Log shipping, Elasticsearch client, query language, admin UI                                                                                                                                                 | `ShippingCheckpoint`                                    | Student 3                    |

Dependencies are checked by module, not by app (`core/tests/unit/test_architecture.py`), because the real calls go both ways between apps:

- The data layer points one way: `accounts` <- `organizations` <- `repositories`. `models.py`, `managers.py` and `enums.py` import no service, view, form, access or permission module, so the enums a model needs live in `enums.py` (`repositories/enums.py` holds `Visibility` and `AccessLevel`, `access.py` re-exports `AccessLevel`).
- Services may call down: `organizations.services` calls `repositories.services` (deleting an organization deletes its repositories), `repositories.services` calls `registry.client`. No import cycle between modules is allowed.
- `registry` has two sides. The client side (`exceptions`, `client`, `mock_client`, `http_client`) imports no other app, so `repositories` and `organizations` can use it. The server side (`scopes`, `tokens`, `keys`, `sync`, views) imports `repositories`. `explore` imports `repositories`. `analytics` uses only `accounts` and `core`, and `analytics/logquery/` is plain Python without Django.
- `core` imports no other app, it uses `apps.get_model`. Python imports of other apps go through the contracts in 3.5. Imports are written `from apps.<app> import ...` (never `import apps.<app>`, the name `apps` also means `django.apps.apps` and the `apps` argument of migrations).
  Each app keeps its own `urls.py`, the packages `views/` and `forms/` (one module per feature area), `services.py`, `tests/unit/`, `tests/integration/` and, where it has models, `tests/factories.py`. Apps have no templates, all templates and static files live in `app/frontend/` (3.7, section 9). Layers and the module map of every app are in [STRUCTURE.md](STRUCTURE.md).
  Ownership exceptions (files of an app written by another student): Student 1 writes the UI part of `core` (`app/apps/core/templatetags/ui.py`, `app/apps/core/dialogs.py`, `app/apps/core/views/home.py`, `app/apps/core/views/style_guide.py`, `app/apps/core/views/errors.py`, UI-01) and `app/apps/repositories/views/stars.py` with the star functions of `app/apps/repositories/services.py` (STAR-01). Student 2 writes `registry/`, the `registry` service in compose and the `/v2/` block in `nginx/nginx.conf` (REG-02). The foundation files of the skeleton (models, factories, `app/apps/core/namespaces.py`, `app/apps/core/badges.py`, `app/apps/core/cache.py`, `app/apps/accounts/permissions.py`) belong to nobody and are changed by whoever needs it in a small PR. In `app/frontend/`, each feature folder (`core`, `accounts`, `explore`, `repositories`, `organizations`, `analytics`) belongs to the owner of the app of that name, except that `core/` (home, style guide) and `common/` belong to Student 1 (UI-01), and `common/errors/503.html` (REG-05) is written by Student 2.

### 3.5 Contracts between apps

Signatures are fixed now so students can code against each other without waiting. The foundation items (models, managers and querysets, `app/apps/core/*`, `app/apps/accounts/permissions.py`, factories) are complete and tested in the skeleton, so nobody waits for them. Everything else below is written by the task that owns it, the signatures are what to code against.

```python
# app/apps/accounts/models.py
class Role(TextChoices): SUPER_ADMIN, ADMIN, USER
class PublisherBadges(Model): verified_publisher, sponsored_oss      # abstract mixin of User and Organization, plain boolean flags
# User(PublisherBadges, AbstractBaseUser) fields: username, email, first_name, last_name, bio, role, must_change_password, date_joined (+ the two badge flags)
# User prop: is_admin (role is ADMIN or SUPER_ADMIN). Every other role check compares `role` directly.

# app/apps/accounts/permissions.py   (decorators and matching mixins)
role_required(*roles), admin_required, super_admin_required, regular_user_required

# app/apps/core/badges.py   (presentation helpers, nothing is stored)
class Badge(TextChoices): OFFICIAL, VERIFIED_PUBLISHER, SPONSORED_OSS   # names for the Explore filter, set_badge and the badge component
badges_for(obj) -> list[Badge]    # User or Organization: its flags. Repository: OFFICIAL, or the flags of its owner. Lists need select_related("owner_user", "owner_org")

# app/apps/accounts/badges.py
set_badge(target, badge, enabled, actor) -> None   # target: User with role USER or Organization, badge: VERIFIED_PUBLISHER or SPONSORED_OSS. Saves, logs, bump_version("explore")

# app/apps/repositories/access.py
class AccessLevel(IntEnum): NONE = 0; READ = 1; WRITE = 2; ADMIN = 3     # defined in repositories/enums.py, re-exported here
get_access(user, repo) -> AccessLevel        # user may be anonymous
visible_to(user) -> QuerySet[Repository]     # repos with at least READ
Repository.get_absolute_url() -> "/r/<owner>/<name>/" or "/_/<name>/"   # templates always use it
Repository.objects.public(), .with_badge(*badges)   # with_badge is any-of over is_official and the owner's flags, used by Explore

# app/apps/repositories/services.py
create_repository(*, owner, name, description, visibility, creator) -> Repository   # owner: User, Organization, or None (official, admins only)
update_repository(repo, *, description, visibility) -> Repository
delete_repository(repo) -> None              # registry first, then DB. Raises RegistryError
delete_tag(tag) -> None
can_star(user, repo) -> bool                 # user may be anonymous
toggle_star(user, repo) -> bool              # True when starred now. Raises PermissionDenied
remove_organization_stars(user, organization) -> None   # called when the user joins the organization (ORG-02)

# app/apps/registry/client.py
class RegistryClient(ABC): list_tags(path) -> list[str], get_tag_info(path, tag) -> TagInfo(digest, size_bytes, media_type),
                           delete_tag(path, tag) -> None, delete_manifest(path, digest) -> None, ping() -> bool
# every method except ping raises RegistryUnavailable when the registry cannot be reached
get_registry_client() -> RegistryClient      # MockRegistryClient (registry/mock_client.py) when UKS_TEST_DB=ON
# app/apps/registry/sync.py
sync_repository(repo) -> SyncResult

# app/apps/core/cache.py
get_or_set_versioned(namespace, key, ttl, builder); bump_version(namespace)
```

### 3.6 URL map (fixed now, in the skeleton every route answers 501 with a hello-world page)

| App           | Routes                                                                                                                                                                                                                                                                                                                                                                                    | URL names (`app:name`)                                                                                                                                                                                          | Access                                                                              |
| ------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- |
| core          | `/`, `/health/`, `/ui/`, `/ui/dialog/`                                                                                                                                                                                                                                                                                                                                                    | `home`, `health`, `style_guide`, `style_guide_dialog`                                                                                                                                                           | all, probes, DEBUG only                                                             |
| accounts      | `/accounts/register/`, `login/`, `logout/` (POST), `password/`, `profile/`, `profile/edit/`                                                                                                                                                                                                                                                                                               | `register`, `login`, `logout`, `password_change`, `profile`, `profile_edit`                                                                                                                                     | anonymous / signed in                                                               |
| accounts      | `/accounts/admins/`, `/accounts/admins/new/`                                                                                                                                                                                                                                                                                                                                              | `admin_list`, `admin_create`                                                                                                                                                                                    | super admin                                                                         |
| accounts      | `/accounts/users/`, `/accounts/users/<username>/badges/` (POST)                                                                                                                                                                                                                                                                                                                           | `user_search`, `user_badges`                                                                                                                                                                                    | admins                                                                              |
| explore       | `/explore/`                                                                                                                                                                                                                                                                                                                                                                               | `search`                                                                                                                                                                                                        | all                                                                                 |
| repositories  | `/repositories/`, `/repositories/new/`                                                                                                                                                                                                                                                                                                                                                    | `mine`, `create`                                                                                                                                                                                                | regular users                                                                       |
| repositories  | `/repositories/official/`, `/repositories/official/new/`                                                                                                                                                                                                                                                                                                                                  | `official_list`, `official_create`                                                                                                                                                                              | admins                                                                              |
| repositories  | `/r/<owner>/<name>/` and its `tags/`, `tags/<tag>/delete/`, `settings/`, `delete/`, `star/` (POST)                                                                                                                                                                                                                                                                                        | `detail`, `tags`, `tag_delete`, `settings`, `delete`, `star`                                                                                                                                                    | by access level                                                                     |
| repositories  | `/_/<name>/` and the same suffixes                                                                                                                                                                                                                                                                                                                                                        | `official_detail`, `official_tags`, `official_tag_delete`, `official_settings`, `official_delete`, `official_star`                                                                                              | official repos                                                                      |
| organizations | `/orgs/`, `/orgs/new/`                                                                                                                                                                                                                                                                                                                                                                    | `list`, `create`                                                                                                                                                                                                | regular users                                                                       |
| organizations | `/orgs/admin/`, `/orgs/<namespace>/badges/` (POST)                                                                                                                                                                                                                                                                                                                                        | `admin_list`, `badges`                                                                                                                                                                                          | admins                                                                              |
| organizations | `/orgs/<namespace>/` (Repositories section), `members/`, `members/add/` (POST), `members/<username>/remove/` (POST), `teams/`, `teams/new/`, `teams/<id>/` (members and repository permissions), `teams/<id>/members/add/` (POST), `teams/<id>/members/<username>/remove/` (POST), `teams/<id>/edit/`, `teams/<id>/delete/`, `teams/<id>/permissions/` (POST), `settings/`, `deactivate/` | `detail`, `members`, `member_add`, `member_remove`, `teams`, `team_create`, `team_detail`, `team_member_add`, `team_member_remove`, `team_edit`, `team_delete`, `team_permission_set`, `settings`, `deactivate` | `detail` for all, the rest for members (everybody else gets 403), owner for changes |
| registry      | `/registry/token/`, `/registry/events/`                                                                                                                                                                                                                                                                                                                                                   | `token`, `events`                                                                                                                                                                                               | Docker CLI, registry                                                                |
| analytics     | `/analytics/`                                                                                                                                                                                                                                                                                                                                                                             | `search`                                                                                                                                                                                                        | admins                                                                              |
| nginx         | `/v2/`, `/static/`, `/media/`                                                                                                                                                                                                                                                                                                                                                             | -                                                                                                                                                                                                               | Docker CLI, browsers                                                                |

### 3.7 Project layout

The root has one folder for every container whose files we write, named like its Compose service, and everything we code lives in the Django service folder `app/`. The whole tree exists from the first commit as placeholders (hello-world pages, view classes answering 501, no-op commands, empty modules), so every later file has a place. Tree, layers, module map and a "where does it go" table: [STRUCTURE.md](STRUCTURE.md). Pages, dialogs and components: [FRONTEND.md](FRONTEND.md).

| Part                                           | Folder                                                                                                                                                   |
| ---------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Django service `app` (also runs `log-shipper`) | `app/`: `config/` (settings, root routes), `apps/` (the seven apps of 3.4), `frontend/`, `Dockerfile`, `entrypoint.sh`, requirements, tool configuration |
| Reverse proxy `nginx`                          | `nginx/` (`nginx.conf`)                                                                                                                                  |
| Registry `registry`                            | `registry/` (`config.yml`)                                                                                                                               |
| Stack                                          | `docker-compose.yml`, `.env.example`, `secrets/`                                                                                                         |
| Pipelines                                      | `.github/` (workflows, issue and pull request templates)                                                                                                 |
| Scripts                                        | `scripts/` (`registry_spike/`: its script and compose file, it drives a throw-away registry from outside)                                                |
| Documentation                                  | `docs/`                                                                                                                                                  |

- Stock containers (`db`, `cache`, `elasticsearch`) have no folder, they are defined by image, environment and volumes in Compose. A new container with files of ours gets a new root folder named like its service.
- Paths in the documents start at the repository root, Python imports start at `app/` (`apps.accounts.models`). Django commands run inside `app/`, Compose commands at the root.
- Layers inside an app: `urls` to thin `views` to `forms` (validate input) to `services` (use cases, the only code that changes data and logs business events) to `models` and `managers`. Who may do what is decided in `permissions.py` and `access.py`.
- `views/` and `forms/` are packages with one module per feature area, so two tasks of one app rarely edit the same file.
- The frontend is grouped by feature (a folder per app that has pages) plus `common/`. A page, dialog or component is a folder named after its URL name or its own name with `<name>.html` and, only when needed, `<name>.css` and `<name>.js`. A subpage or a dialog is a folder inside the page it belongs to, so the folder tree mirrors the URL tree. The URL of a frontend file is `/static/` plus its path under `app/frontend/`.
- Every file has an owning task (the module map of STRUCTURE.md). A new file goes where STRUCTURE.md section 4 says. The tree is a default, not a law: a better place is a small pull request that moves the file and updates STRUCTURE.md or FRONTEND.md. Three guard tests keep the tree honest: URL map, frontend structure and architecture (section 10).
- `docs/` holds this specification, [STRUCTURE.md](STRUCTURE.md), [FRONTEND.md](FRONTEND.md), the diagrams in `docs/uml/` (the class diagram now, the others with the final documentation) and the documents the tasks write: `REGISTRY.md`, `TESTING.md`, `ARCHITECTURE.md` and `DEMO.md`.

---

## 4. Domain model

### 4.1 Entities

| Entity                     | Fields                                                                                                                                                                                  | Constraints                                                                                                                                                                                                                                                                                                                                                               |
| -------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `User`                     | username, email, password, first_name, last_name, bio (<=200), role (`Role`), verified_publisher (bool), sponsored_oss (bool), must_change_password, date_joined                        | username and email are stored lowercased and unique. Username is a namespace name (4.2). Exactly one `SUPER_ADMIN`: the setup command creates it, and a partial unique constraint on `role` prevents a second. The model extends `AbstractBaseUser`, so there are no `is_staff`, `is_superuser`, groups or permissions, `role` is the only authority                      |
| `Organization`             | namespace, name, description, image (optional), owner -> User, verified_publisher (bool), sponsored_oss (bool), created_at                                                              | namespace unique, never changes, namespace name (4.2). The name is only the shown text (4.2). Deleting removes members, teams, repositories                                                                                                                                                                                                                               |
| `Membership`               | user, organization, joined_at                                                                                                                                                           | unique (user, organization). The owner always has one and cannot be removed                                                                                                                                                                                                                                                                                               |
| `Team`                     | organization, name, description                                                                                                                                                         | unique (organization, name). Name rule in 4.2                                                                                                                                                                                                                                                                                                                             |
| `TeamMembership`           | team, user                                                                                                                                                                              | unique (team, user). The user must be a member of the team's organization. Removing an org member removes team memberships                                                                                                                                                                                                                                                |
| `Repository`               | name, description (<=100), visibility (`PUBLIC`/`PRIVATE`), owner_user -> User (null), owner_org -> Organization (null), is_official, created_by -> User (null), created_at, updated_at | Exactly one of: owner_user, owner_org, or (both null and is_official), enforced by a `CheckConstraint`. Uniqueness needs three partial unique constraints because NULLs are distinct: (owner_user, name) where owner_user is set, (owner_org, name) where owner_org is set, (name) where is_official. Property `registry_path`: `<owner>/<name>` or `<name>` for official |
| `Tag`                      | repository, name, digest, size_bytes, media_type, pushed_at                                                                                                                             | unique (repository, name). Filled only by registry sync, never by forms. Several tags may share one digest                                                                                                                                                                                                                                                                |
| `TeamRepositoryPermission` | team, repository, access (`READ`/`WRITE`/`ADMIN`)                                                                                                                                       | unique (team, repository). Team and repository belong to the same organization. Only `READ`, `WRITE`, `ADMIN` are stored, `NONE` exists only as a computed result of `get_access`                                                                                                                                                                                         |
| `Star`                     | user, repository, created_at                                                                                                                                                            | unique (user, repository)                                                                                                                                                                                                                                                                                                                                                 |
| `ShippingCheckpoint`       | path, inode, offset, updated_at                                                                                                                                                         | path unique, one row per log file                                                                                                                                                                                                                                                                                                                                         |
| `LogEntry`                 | timestamp, level, logger, message, exc (optional), extras                                                                                                                               | Elasticsearch document only, not a Django model                                                                                                                                                                                                                                                                                                                           |

The class diagram (`docs/uml/class-diagram.drawio`) draws exactly these entities, one box each, with the enumerations `Role`, `Visibility`, `AccessLevel` and `LogLevel`. It shows only the rules that the structure cannot express (one super admin, the owner of a repository, team and repository in the same organization), everything else is in the table above. `[0..1]` marks an optional attribute, `/` a derived one, a filled diamond a composition (memberships die with their organization, team memberships with their team, teams with their organization, tags with their repository). The two badge flags come from the abstract `PublisherBadges` mixin (3.5) and are drawn in both `User` and `Organization`.

The table holds structural constraints, the database enforces them. Role rules (only `USER` accounts own repositories and organizations, join organizations and teams, star and carry badges, 4.2) and cross-table rules (a team member belongs to the team's organization, a grant links a team and a repository of the same organization) are enforced by views and services, there is no model-level validation for them.

### 4.2 Name rules

- Namespace names (username, organization namespace): 4-30 characters, `[a-z0-9]` only, input lowercased.
- One global name space: a name cannot be used by a user, an organization and an official repository at the same time (the name is the prefix of `prefix/repository`, an official repository is just a name). Checked by `app/apps/core/namespaces.py` (`is_name_taken(name)`), used by every create form.
- Reserved (to prevent impersonation): `library`, `admin`, `administrator`, `official`, `root`, `superadmin` (only the setup command may create it).
- Repository name: 2-100 characters, `[a-z0-9]+([._-][a-z0-9]+)*`, unique per owner. Official repository names follow the same pattern and also live in the global name space.
- Organization name: 2-50 characters, any text, not unique. URLs and image paths use the namespace, so renaming changes nothing else.
- Team name: 2-50 characters, any text, unique per organization. URLs use the team id, so renaming changes nothing else.
- Tag names are whatever the registry accepts.
- The cross-table check `is_name_taken` runs inside the create service. Two simultaneous sign-ups with the same new name could in theory both pass it, the per-table unique constraints still hold. The race is accepted.
- Only accounts with role `USER` own repositories and organizations, join organizations and teams, star repositories and carry badges. Views and services enforce it: create views use `regular_user_required`, the member search of FR-ORG-6 and the user search of FR-ADM-1 list `USER` accounts only (A3).

### 4.3 Access rules (single source: `app/apps/repositories/access.py`)

| Actor                                       | Public repo                       | Private repo | Notes                                                    |
| ------------------------------------------- | --------------------------------- | ------------ | -------------------------------------------------------- |
| Anonymous                                   | READ                              | NONE         |                                                          |
| Regular user, personal repo of someone else | READ                              | NONE         |                                                          |
| Owner of a personal repo                    | ADMIN                             | ADMIN        |                                                          |
| Org owner                                   | ADMIN                             | ADMIN        | all repos of the org                                     |
| Org member without a grant                  | READ                              | NONE         | membership alone gives no access to private repos (A2)   |
| Team grant READ / WRITE / ADMIN             | READ / WRITE / ADMIN              | same         | per (team, repo), highest grant of the user's teams wins |
| Creator of an org repo, still a member      | ADMIN                             | ADMIN        | so a member can push to what they just created (A7)      |
| Non-member of the org                       | READ                              | NONE         |                                                          |
| Admin or super admin, official repo         | ADMIN                             | ADMIN        |                                                          |
| Admin or super admin, any other repo        | like any user (no special rights) | NONE         | admins cannot create personal repos or organizations     |
| Anyone else, official repo                  | READ                              | NONE         | private official repos are visible to admins only        |

Switch for A2: `ORG_MEMBERS_READ_ALL = False` in `app/apps/repositories/access.py`. Setting it to `True` gives every org member READ on every org repo.
Meaning of levels: READ = view and pull. WRITE = READ + push + delete tags. ADMIN = WRITE + edit settings + delete repository.
A user who cannot see an object gets 404, a user who sees it but may not act gets 403. `visible_to(user)` must return exactly the repositories for which `get_access` is at least READ, one test checks the whole matrix.

### 4.4 Badges

`Docker Official Image` comes from `Repository.is_official`. `Verified Publisher` and `Sponsored OSS` are independent flags (none, one or both, A1) on every publisher, that is on `User` (regular users) and on `Organization` (A8). A repository shows the flags of its owner, so every repository of a badged user or organization carries the badge. Official repositories have no owner and show only the official badge. There is no stored list of badges: `badges_for(obj)` in `app/apps/core/badges.py` reads the flags for the UI (3.5), and Explore filters with `Repository.objects.with_badge(...)`.

---

## 5. Functional requirements

### FR-CORE - Application shell

- FR-CORE-1 Home `/`: anonymous visitors see a short intro, a search box that submits to Explore, and Login / Register buttons. A signed-in regular user is redirected to Repositories, an admin to Official repositories.
- FR-CORE-2 Navigation is a vertical sidebar on the left, there is no header and no footer. Items depend on the role. Anonymous: Explore, Login, Register. Regular user: Explore, Repositories, Organizations. Admin: Explore, Official repositories, Users, Organizations, Analytics. Super admin: the admin items plus Administrators. Every signed-in role has the account block (profile, change password, logout) at the bottom of the sidebar. Items a role cannot use are never shown. Login, registration and password change have no sidebar, only the logo and a centred form. Below 768 px the sidebar is a drawer.
- FR-CORE-3 `/health/` returns 200 when the app can reach its database (compose healthchecks).
- FR-CORE-4 Styled 403, 404 and 500 pages. All timestamps are shown in UTC and labelled as such.

### FR-SET - Setup

- FR-SET-1 After migrations, `manage.py setup_super_admin` creates exactly one `SUPER_ADMIN` (`superadmin`). Running again does nothing. The container entrypoint runs it on every start.
- FR-SET-2 The generated password (>= 20 random characters) is written to `SUPER_ADMIN_PASSWORD_FILE` (default `./secrets/superadmin_password.txt`, bind-mounted so it is readable on the host). It is never printed or logged. The README names this path. File mode is 0644 inside the git-ignored `secrets/` directory, because a 0600 file owned by the container user would be unreadable on a Linux host. Fallback: `docker compose exec app cat /app/secrets/superadmin_password.txt`.
- FR-SET-3 The account has `must_change_password=True`. Until changed, every page except password change, logout, static and health redirects to the password change page, and `docker login` is refused. The new password must differ from the generated one. After the change the super admin has full access and stays signed in (`update_session_auth_hash`).

### FR-AUTH - Accounts

- FR-AUTH-1 Roles: anonymous, regular user, admin, super admin (exactly one).
- FR-AUTH-2 Sign-up: username, email, password + confirmation, optional first and last name. Rules from 4.2, Django password validators. Creates a `USER` and signs them in.
- FR-AUTH-3 Login with username or email (case-insensitive) and password, logout by POST, safe `next` redirect. Failed logins are logged as WARNING.
- FR-AUTH-4 Profile (all roles): shows username, names, email, bio, role, joined date, badges, namespace. Edit names, email, bio. Username is immutable. Change password.
- FR-AUTH-5 Regular users see their starred repositories on the profile (FR-STAR-3).
- FR-AUTH-6 Super admin only: list administrators, create an administrator (username, email, initial password). New admin has `must_change_password=True`. Reserved names are allowed for admins, uniqueness still applies.
- FR-AUTH-7 Anonymous users are redirected to login, wrong role gets 403.

### FR-ADM - Admin works with users

- FR-ADM-1 Any admin searches regular users (username or email contains), paginated.
- FR-ADM-2 Any admin switches each badge (Verified Publisher, Sponsored OSS) of a user on or off independently. The badge appears on the user's profile, on their repositories in Explore and on repository pages. Changes are logged.
- FR-ADM-3 Any admin searches organizations (name or namespace contains), paginated, and switches the same two badges of an organization independently (A8). The badge appears on the organization page, on its repositories in Explore and on repository pages. Changes are logged.

### FR-EXP - Explore

- FR-EXP-1 Anyone, including anonymous users, searches public repositories. Private ones never appear.
- FR-EXP-2 Results are sorted by relevance (formula in 5.1). Empty query sorts by stars, then recently updated.
- FR-EXP-3 Filter by badge: Docker Official Image, Verified Publisher, Sponsored OSS (multi-select, any-of). A repository matches Docker Official Image when `is_official` is set and Verified Publisher or Sponsored OSS when the flag is set on its owner, a user or an organization (4.4). Paginated, 12 per page.
- FR-EXP-4 Each result shows name, short description, badges, star count, last updated, owner.
- FR-EXP-5 Opening a result shows the repository detail page (FR-REPO-3).
- FR-EXP-6 Results are cached in Redis for 60 s with version-based invalidation (`bump_version("explore")` on repository, tag, star and badge changes).

### FR-REPO - Repositories

- FR-REPO-1 "Repositories" home lists repositories owned by the user and those of organizations the user belongs to that the user may see (public ones, private ones with access). Filter by name text, owner (me / each org) and visibility. Sorted by last update, 12 per page, links to details. Admins who open this page are redirected to Official repositories.
- FR-REPO-2 Create: name, description (optional), visibility (default public), owner = self or one of the user's organizations. Admins get 403. In an organization the creator gets ADMIN on the new repository (A7). The registry needs no action, the repository is created there on first push.
- FR-REPO-3 Detail page (public repos visible to all): description, owner (plain text, a link to the organization page for its members only), badges, star count with a button to star or unstar (FR-STAR-1), 5 newest tags with link to all, last updated, copyable commands (`docker login`, `docker tag`, `docker push`, `docker pull`). Management links depend on access level.
- FR-REPO-4 Settings (ADMIN access): change description and visibility. Name is immutable.
- FR-REPO-5 Tags page: all tags (name, digest, size, pushed at), sort by newest / oldest / name / size, filter by name text, 25 per page.
- FR-REPO-6 Delete tag (WRITE or above): a confirmation page, then only the chosen tag is removed, other tags of the same image stay. The tag is deleted in the registry first, then its row. The image is deleted too when no other tag uses it.
- FR-REPO-7 Delete repository (ADMIN): confirmation by typing the name. Registry images are deleted first, then the repository with tags, stars and permissions. If the registry fails, an error is shown and the repository stays with its tags, stars and permissions. Images deleted before the failure stay deleted, the next attempt deletes the rest.
- FR-REPO-8 Private repositories return 404 to users without READ.

### FR-ORG - Organizations

- FR-ORG-1 List of organizations the user belongs to, link to details, create button.
- FR-ORG-2 Create: namespace and name (4.2), description, optional image (png/jpg/webp, <= 2 MB, verified with Pillow). Creator becomes owner and member. Admins get 403.
- FR-ORG-3 Detail page, visible to all (anonymous visitors included): the organization's image, name, namespace, description and badges and the section Repositories. The sections Members and Teams are for members only and Settings for the owner only: anonymous visitors are sent to login, everybody else (admins included) gets 403 and does not see these tabs.
- FR-ORG-4 Owner edits name, description and image. The namespace never changes.
- FR-ORG-5 Owner deactivates the organization (type the namespace to confirm): members, teams, all repositories (with registry images) and the organization are removed.
- FR-ORG-6 Members: every member sees all members. The owner searches users (regular users only, username contains, existing members excluded) and adds them, and removes members (also from teams). The owner cannot be removed.
- FR-ORG-7 Teams: every member sees all teams and their members. The owner creates, renames and edits teams, adds or removes org members to a team, deletes a team.
- FR-ORG-8 Team permissions: the owner sets, per team and per org repository, `READ` (read-only), `WRITE` (read+write) or `ADMIN`, or removes the grant. Semantics in 4.3.
- FR-ORG-9 Repositories section: everyone lists and searches the org repositories they may see (visitors the public ones, members also the private ones they have access to, the owner sees all). Any member can create a repository for the organization (FR-REPO-2).

### FR-OFF - Official repositories

- FR-OFF-1 Any admin creates an official repository: name without prefix (unique, also in the global name space), description, visibility.
- FR-OFF-2 Any admin edits, deletes and manages tags of every official repository (FR-REPO-4..7 rules). Only admins can push to official repositories, everyone can pull public ones.
- FR-OFF-3 Admin list at `/repositories/official/`. Public official repositories show the "Docker Official Image" badge, appear in Explore and can be filtered.

### FR-STAR - Bonus

- FR-STAR-1 A regular user stars or unstars (POST toggle) a public repository that is not theirs and does not belong to one of their organizations. The rules apply to a new star, an existing one can always be removed. Joining an organization removes the stars the user gave to its repositories.
- FR-STAR-2 Star count is shown on repository detail and Explore cards (count of distinct users).
- FR-STAR-3 The profile lists starred repositories the user can still see (a repository turned private disappears from the list), last updated first, 12 per page.

### FR-REG - Registry integration (details in section 6)

- FR-REG-1 Distribution registry reachable through nginx at `/v2/`, token auth, delete enabled, notifications configured.
- FR-REG-2 Token endpoint `/registry/token/` (GET and POST OAuth2 password grant) issues JWTs with the actions the user is allowed (4.3).
- FR-REG-3 Push is allowed only to repositories that already exist in the app. Official repositories only for admins.
- FR-REG-4 Users never get `delete` or catalog scopes. The app uses its own internal token for delete and list calls.
- FR-REG-5 Webhook `/registry/events/` (bearer secret) keeps `Tag` rows in sync.
- FR-REG-6 `manage.py sync_registry [--repository path]` resyncs everything.
- FR-REG-7 `manage.py generate_registry_keys` creates key pair and certificate if missing.
- FR-REG-8 Registry down means a friendly error page and no change in the database. Only deleting a whole repository can stop halfway in the registry (FR-REPO-7).
- FR-REG-9 Verified by hand with the real Docker CLI on the final stack (login, push, pull, anonymous pull of public, private denied, tag delete). Garbage collection is documented in `docs/REGISTRY.md` (6.3), no tooling around it.
- FR-REG-10 The unmodified Docker CLI works against the registry like against Docker Hub for the commands of 6.5 (login, logout, push, pull by tag and digest, multi-arch, manifest inspection), on Linux and on Docker Desktop (Windows) with the containerd image store on and off. Commands that cannot work are listed in 6.5.

### FR-ANA - Analytics (details in section 7)

- FR-ANA-1 The app writes JSON log lines to `LOG_DIR/app.json.log` for every request and every business event (table in 8.2).
- FR-ANA-2 `manage.py ship_logs` periodically sends new lines to Elasticsearch, resumable and without duplicates, running as the `log-shipper` container.
- FR-ANA-3 Admins (not regular users) search logs by date and time (before / after), level and text (word or phrase).
- FR-ANA-4 Admins write a logical query with `AND`, `OR`, `NOT` and parentheses. The app translates it to an Elasticsearch query and shows results sorted by relevance.
- FR-ANA-5 UI: simple form, advanced query box with syntax help and examples, a click-based query builder that writes the query text, results table (time, level, logger, message), 50 per page, readable error when the query is invalid or Elasticsearch is down. Times are entered and shown in UTC.

### 5.1 Explore relevance (FR-EXP-2)

Query is lowercased and split by whitespace into tokens. For each repository:
`score = sum over tokens of (name equals token: 100, name starts with: 60, name contains: 30, owner name contains: 15, description contains: 10)`
`+ 40 if official`. Ties: star count descending, then `updated_at` descending.
Implemented with ORM `Case/When` annotations so it runs on SQLite and PostgreSQL. Repositories with score 0 for all tokens are excluded.

### NFR - Non-functional requirements

- NFR-1 All configuration comes from environment variables, no secrets in git or logs.
- NFR-2 CSRF enabled, Django password hashing, uploads validated, state changes only by POST.
- NFR-3 No N+1 queries on list pages (`select_related` / `prefetch_related`), all lists paginated.
- NFR-4 Containers survive restarts (idempotent startup, healthchecks, named volumes).
- NFR-5 Every feature logs its events (8.2) with the logging conventions in 8.1.
- NFR-6 Basic accessibility: labels on inputs, visible focus, contrast from the design tokens.
- NFR-7 `manage.py seed_demo` loads repeatable demo data (users, an organization with teams and grants, public and private repositories with tags, badges, an official repository) for manual cross-testing, UI work and the defense demo.

---

## 6. Registry integration

### 6.1 Push flow (`docker push localhost:8080/alice/app:v1`)

1. Docker CLI calls `/v2/` through nginx. Registry answers 401 with `WWW-Authenticate: Bearer realm="<REGISTRY_TOKEN_REALM>",service="<SERVICE>",scope="repository:alice/app:pull,push"`.
2. Client calls `/registry/token/?service=...&scope=...` with Basic credentials (username or email + password). Django authenticates, resolves `Repository` by `registry_path`, computes the allowed actions with `get_access`, signs the token.
3. Client retries with `Authorization: Bearer <jwt>`. Registry verifies signature (`rootcertbundle`) and `access` claims, stores blobs and manifest.
4. Registry sends a notification to `/registry/events/`. The app reads the tag list and manifests through the registry API (internal token) and updates `Tag` rows.

### 6.2 Token details

- JWT RS256. Claims: `iss` = issuer, `sub` = username (empty for anonymous), `aud` = service, `iat`, `nbf`, `exp` (+5 min), `jti`, `access` = `[{"type":"repository","name":"alice/app","actions":["pull","push"]}]`.
- Header `kid` is the RFC 7638 thumbprint of the public key: SHA-256 of the JSON `{"e":...,"kty":"RSA","n":...}` (keys sorted, no spaces), base64url without padding.
- Action mapping: `pull` if access >= READ, `push` if >= WRITE. Never `delete` or `registry:catalog:*` for users.
- Name resolution: `<name>` (one component) is an official repository, `<owner>/<name>` (two components) is a user or organization repository. Any other shape is denied.
- A request may carry several `scope` parameters (a push also asks `pull` on other repositories for blob mounts), each is evaluated separately. A request without scope (`docker login`) returns a token with empty access for valid credentials and 401 for wrong ones. Without credentials and without scope the answer is an anonymous token.
- Anonymous requests get pull-only tokens for public repositories. Unknown repository or no rights: token with empty actions (registry then answers 401/403 itself).
- Wrong credentials or `must_change_password` returns 401 and logs `Login failed` / `Registry access denied` as WARNING.
- Response JSON: `{"token": ..., "access_token": ..., "expires_in": 300, "issued_at": ...}`. POST with `grant_type=password` must work, Docker Desktop with the containerd image store uses it.
- The CLI also sends `account`, `client_id`, `offline_token` and `access_type`, the endpoint accepts and ignores them. Every failure answers 401 with `{"details": "<reason>"}` (the body Docker Hub uses), the CLI prints the reason after `unauthorized:`, the spike confirms the exact output.

### 6.3 Sync and deletion

- Tag sync (`sync_repository`) lists tags, reads each tag's digest, media type and size (config + layers, summed over the platforms of a multi-arch index, attestation manifests skipped), upserts rows and deletes rows that no longer exist. Idempotent, so every push or delete event simply resyncs the whole repository. A sync runs in one transaction per repository and upserts, the unique constraint stops duplicate rows.
- `pushed_at` = event time or time of the first sync that saw the digest. A sync that changes any tag also updates `Repository.updated_at` (used by Explore and the repository lists).
- Deleting a tag (`DELETE /v2/<name>/manifests/<tag>`) leaves other tags of the image alone. When no other tag points to the image, directly or as a platform of a multi-arch index, its manifest is deleted by digest too. If only this second step fails, the tag is still deleted and a warning is logged. Blobs stay until garbage collection:
  `docker compose exec registry registry garbage-collect --delete-untagged <config file>` (run when nobody pushes). Without `--delete-untagged` untagged images stay, such as the old image of a tag that was pushed again. The platforms of a tagged multi-arch image are kept.
- Deleting a repository lists its tags from the registry (not from the database), deletes every distinct manifest digest, and only then deletes the rows. Layer links of a deleted repository and the platform images of its multi-arch tags stay in registry storage until garbage collection, which is acceptable here.
- Registry config: `storage.delete.enabled: true`, `auth.token.{realm,service,issuer,rootcertbundle}`, `notifications.endpoints` (URL `http://app:8000/registry/events/`, header `Authorization: Bearer <REGISTRY_EVENTS_TOKEN>`, `ignore` for `pull` actions and the `application/octet-stream` blob media type). Only manifest push and delete events should arrive, the handler skips anything else.

### 6.4 Known pitfalls (check them in the first days)

- Pin `registry:3.1.5`. Version 2 cannot delete a single tag and expects another `kid` format (libtrust).
- Docker treats `localhost` registries as insecure, so plain HTTP works only for `localhost`. Other host names need TLS or `insecure-registries`.
- The realm is called by the Docker daemon (inside the VM on Docker Desktop). `http://localhost:8080/registry/token/` through nginx works there. Fallback: `host.docker.internal`.
- Nginx `/v2/` block needs `client_max_body_size 0`, `proxy_request_buffering off`, `proxy_buffering off`, `proxy_http_version 1.1`, long timeouts, `Host $http_host`.
- The registry reads the certificate only at start, so keys must exist before it starts (`depends_on: app healthy`).
- Nginx answers 404 for `/registry/events/` from outside: only the registry calls it, directly as `http://app:8000`, so the shared secret is not the only protection.
- Registry notifications are retried, so the handler must be idempotent and fast.
- The registry calls the app directly as `http://app:8000`, so `app` must be in `DJANGO_ALLOWED_HOSTS`.
- Nginx must start even when `registry` is not up yet: use `resolver 127.0.0.11 valid=10s` and a variable in `proxy_pass` for the `registry` and `app` upstreams, otherwise it fails with "host not found in upstream".
- `/registry/token/` and `/registry/events/` authenticate themselves (Basic or bearer secret). They are exempt from CSRF, session login and the forced-password-change middleware.

### 6.5 Docker CLI compatibility

The unmodified `docker` CLI is the only client. Compatible means that each command below behaves like it does against Docker Hub. REG-01 checks rows 1 to 5 and 10 by hand on every OS the team uses, REG-05 repeats rows 1 to 10 by hand on the final stack and records every result in `docs/REGISTRY.md`.

| #   | Command                                                                                                 | Expected                                                                                                                                         | Built in       |
| --- | ------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ | -------------- |
| 1   | `docker login localhost:8080` (username or email, password)                                             | Succeeds for valid credentials. A wrong password or an account that must change its password fails and the CLI prints the reason                 | REG-03         |
| 2   | `docker logout localhost:8080`                                                                          | Removes the local credentials, nothing on the server                                                                                             | -              |
| 3   | `docker push localhost:8080/<owner>/<name>:<tag>`                                                       | Succeeds with WRITE access to an existing repository, fails with an authorization error for an unknown repository or without WRITE               | REG-02, REG-03 |
| 4   | `docker pull localhost:8080/<owner>/<name>` by tag or by digest                                         | Anonymous for public repositories, after login for private ones with READ access, an authorization error otherwise                               | REG-03         |
| 5   | `docker pull` and `docker push` of an official repository, `localhost:8080/<name>` (one path component) | Same rules, push for admins only                                                                                                                 | REG-03, REP-06 |
| 6   | `docker buildx build --platform linux/amd64,linux/arm64 --push`                                         | The multi-arch index is stored, the tag appears in the app with the summed size                                                                  | REG-04         |
| 7   | `docker manifest inspect`, `docker buildx imagetools inspect`                                           | Work with pull access, nothing to build                                                                                                          | -              |
| 8   | Push an existing tag again, push a second tag of one image                                              | The tag rows follow (new digest, shared digest)                                                                                                  | REG-04         |
| 9   | Delete a tag or a repository in the app, then `docker pull` it                                          | The pull of the deleted tag or repository fails, other tags of the same image still work                                                         | REP-04, REP-05 |
| 10  | Docker Desktop with the containerd image store on and off, Linux engine                                 | Login and push work in all three (the token endpoint serves GET and the POST grant)                                                              | REG-01, REG-03 |
| 11  | A host name other than `localhost` (second laptop)                                                      | The stack sets `HTTP_BIND=0.0.0.0`, the daemon needs `insecure-registries` in its configuration, no TLS in this project. Documented step by step | REG-05, DOC-01 |

Not supported, and listed as such in `docs/REGISTRY.md`: `docker search` against our host (Distribution has no search API, the Explore page replaces it), the `library/` prefix of Docker Hub official images (official repositories are addressed by `<name>`), personal access tokens and two-factor login (the account password is used) and a different default registry of the CLI (an image name without a host always means Docker Hub, `registry-mirrors` apply to Docker Hub only).

---

## 7. Analytics

### 7.1 Log format and shipping

- One JSON object per line in `app.json.log`: `timestamp` (UTC ISO 8601), `level` (`DEBUG|INFO|WARNING|ERROR|CRITICAL`), `logger`, `message`, plus flat `extra` fields (`method`, `path`, `status`, `duration_ms`, `user`, `client_ip`, `repo`, ...). Console gets the plain text format. Several gunicorn workers append to the same file, so one log call writes exactly one line (tracebacks go into an `exc` field).
- `ship_logs [--once] [--interval N]` reads from the stored offset (`ShippingCheckpoint`), sends bulk requests of 500, stores the new offset only after Elasticsearch accepted the batch, skips a line that is still being written, uses a deterministic document id (`sha1(path + offset)`) so retries never duplicate, restarts at offset 0 when the file became smaller than the offset or its inode changed (nothing rotates the file in this project, this only guards against a manual truncate or delete), and retries when Elasticsearch is down.
- Index `app-logs`: `timestamp` date, `level` keyword, `logger` keyword, `message` text, other fields keyword (dynamic template). Created by `init_elasticsearch` or on first ship.
- The Elasticsearch client is obtained through `apps.analytics.elastic.get_client()`. Tests inject a fake.
- Why a separate container: gunicorn runs several workers, so a shipper inside the app would run several times and duplicate lines. One sidecar per log file, restartable on its own, with the same image (no extra build) and about 50 MB RAM. Filebeat is the fallback if the shipper turns out troublesome. We keep our own code because it is unit-testable and needs no extra image or index template setup.

### 7.2 Query language (module `app/apps/analytics/logquery/`: lexer, parser, translator)

```
expr     := or_expr
or_expr  := and_expr ( "OR" and_expr )*
and_expr := not_expr ( "AND" not_expr )*
not_expr := "NOT" not_expr | primary
primary  := "(" expr ")" | criterion
criterion:= "level:" LEVEL | "before:" ISO8601 | "after:" ISO8601 | "message:" text | text
text     := WORD | "\"" phrase "\""
```

- Operators are upper case. Precedence `NOT` > `AND` > `OR`. Naive timestamps are treated as UTC. Limits: 1000 characters, nesting depth 10.
- Invalid input raises `QuerySyntaxError(message, position)`, shown to the admin.
- Translation to an Elasticsearch `bool` query: `AND` -> `must`, `OR` -> `should` with `minimum_should_match: 1`, `NOT` -> `must_not`. Level and time criteria are `constant_score` filters (no score noise), text is `match` (word) or `match_phrase` (phrase) on `message` (scored). Sort: `_score` desc, `timestamp` desc.
- The simple form builds the same syntax tree, so there is one translator.

Example: `(level:warning OR level:error) AND "error occured"` becomes

```json
{
    "bool": {
        "must": [
            {
                "bool": {
                    "should": [
                        {
                            "constant_score": {
                                "filter": { "term": { "level": "WARNING" } }
                            }
                        },
                        {
                            "constant_score": {
                                "filter": { "term": { "level": "ERROR" } }
                            }
                        }
                    ],
                    "minimum_should_match": 1
                }
            },
            { "match_phrase": { "message": "error occured" } }
        ]
    }
}
```

---

## 8. Cross-cutting conventions

### 8.1 Logging

- `logger = logging.getLogger(__name__)`, `%s` arguments (no f-strings), user input with `%r`, never log passwords or tokens, `logger.exception` in `except` blocks.
- Structured data through `extra={...}` using flat, specific names (`repo`, `org`, `target_user`). Do not use reserved LogRecord names.
- Levels: INFO normal events, WARNING handled problems (failed login, denied access, 4xx), ERROR failed operations (5xx, sync failure, registry down).
- `RequestLoggingMiddleware` logs every request except static and `/health/`.

### 8.2 Events every feature must log

| Area          | INFO                                                                                                         | WARNING                                                     | ERROR                             |
| ------------- | ------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------- | --------------------------------- |
| accounts      | registered, login, logout, profile updated, password changed, admin created, badge changed                   | login failed, forbidden                                     | -                                 |
| repositories  | created, updated, deleted, tag deleted, starred                                                              | denied action                                               | -                                 |
| organizations | created, updated, deleted, badge changed, member added/removed, team created/updated/deleted, permission set | denied action                                               | -                                 |
| registry      | token issued, push/delete event received, sync finished                                                      | token denied, bad events token, unknown repository in event | registry unreachable, sync failed |
| analytics     | search executed (admin, query)                                                                               | invalid query                                               | Elasticsearch unreachable         |

### 8.3 Caching

`app/apps/core/cache.py` offers `get_or_set_versioned(namespace, key, ttl, builder)` and `bump_version(namespace)`. Sessions use `cached_db`. An unreachable Redis is logged and ignored: values are built again and sessions come from the database. Explore results are cached (FR-EXP-6). `app/apps/explore/signals.py` bumps the `explore` version on Repository, Tag and Star changes. `set_badge` (ACC-04, used for users and organizations) calls `bump_version("explore")` itself, saving a `User` or `Organization` does not bump it (every login updates `last_login`). Cache must never change results beyond the 60 s TTL.

---

## 9. UI guidelines (one look for three developers)

- **Foundation**: Bootstrap 5 vendored in `app/frontend/common/assets/vendor/` (no CDN at defense), tokens in `common/assets/css/tokens.css` mapped onto Bootstrap variables, shared styles split by topic in `common/assets/css/` (`base`, `buttons`, `tables`, `messages`). Page and component styles live next to their template and are scoped by the root class of the page (FRONTEND.md section 4), a rule that a second page needs moves to the matching shared file. No Node, no TypeScript or Sass, no build step: plain CSS and JavaScript (ES modules).
- **Look**: dark, flat and calm, in the spirit of Material Design but built only from what Bootstrap already has (`data-bs-theme="dark"`, floating labels, form switches, its pagination). No custom form controls and no custom pager.
- **Tokens** (single source): primary Docker blue `#1D63ED`, hover `#3D7BF0`, soft `#12294F`, accent `#279EFF` (links, logo, highlights), ink `#FFFFFF`, muted `#AAAAAA`, background `#202020`, surface `#161616` (cards and tables), sidebar `#141414`, border `#303030`, border of form controls `#6E6E6E`, success `#51A930`, warning `#E0A43A`, danger `#F2596F`, sponsored `#B48CF2`, radius 8 px for controls and 16 px for cards, no shadows, font stack `Roboto, "Segoe UI", system-ui, sans-serif` at 14 px (Roboto vendored). No colors outside the tokens.
- **Badges**: Official = blue filled, Verified Publisher = green outline, Sponsored OSS = purple outline, Private = grey outline.
- **Icons**: `{% icon "name" %}` tag (Material Symbols Outlined, vendored), filled for the active sidebar item. The icon set can be swapped in that one tag.
- **Layout**: every page extends `common/layout/base.html` (blocks `title`, `page_title`, `content`, `page_css`, `page_js`). Login, registration and password change have no sidebar: UI-01 wraps the sidebar in a `sidebar` block, those pages override it with only the logo in the top left corner and centre their form. The shell is a fixed vertical sidebar on the left, darker than the page, with the two-tone logo, the items of the role as in FR-CORE-2 (muted, the active one white) and the account block and logout at the bottom, and the scrolling content next to it, a centred column. There is no top header and no footer. Spacing uses Bootstrap utilities only, no inline styles.
- **Components** in `app/frontend/common/components/<name>/<name>.html`, used through `{% include %}` with the documented parameters: `sidebar`, `messages`, `page_title.html` (title, subtitle, actions), `card.html` (title, template), `form.html` (form, submit_label, cancel_url, crispy), `pagination.html` (page_obj), `empty_state.html` (icon, title, text, action_url, action_label), `badge.html` (kind), `org_avatar.html` (organization, size), `repo_card.html` (repo), `confirm_delete.html` (text, confirm_name, error, submit_label, cancel_url: typed-name or plain confirmation), `copy_command.html` (command), `table_toolbar.html` (filter_form, template, is_filtered, clear_url: search field above the list, filters in a card on the right), `badge_switches.html` (target, badge).
- **Pages and dialogs**: one folder per page and per dialog under `app/frontend/<feature>/`, named after the URL name, holding `<name>.html` and, only when needed, `<name>.css` and `<name>.js`. A subpage or a dialog is a folder inside the page it belongs to, and the repository and organization pages extend their parent page (the shell with the tabs). FRONTEND.md lists all pages, dialogs and components with their tasks. A dialog is a confirmation: a page without JavaScript, a Bootstrap modal with JavaScript.
- **Rules**: one filled blue primary button per page, fixed in the bottom right corner (`btn-fab`) when it creates something, inside the card when it submits a form. List pages have no title, the sidebar already says where you are, pages of one object or form have a heading. Destructive actions are red outline and always go through a confirmation dialog (a page without JS). Lists use `table table-hover align-middle` inside a card, with icon buttons for row actions, or `repo_card`. Empty lists show `empty_state`. Success and error messages use Django messages rendered by the base template. 403, 404 and 500 have styled templates.
- **Style guide page** `/ui/` (DEBUG only) renders every component. A PR that touches UI is checked against it. PR descriptions of UI changes include a screenshot.
- Pages must work without JavaScript. HTMX may refresh a table after typing in a filter.

---

## 10. Testing

- Layout: `app/apps/<app>/tests/unit/test_*.py`, `app/apps/<app>/tests/integration/test_*.py`, `app/apps/<app>/tests/factories.py` (factory_boy).
- **Unit tests** (each class and service function in isolation, no network, `SimpleTestCase` where no DB is needed): models and constraints, validators, forms, `get_access` (full matrix of 4.3), relevance scoring, token signer (`kid`, claims), registry clients (HTTP mocked with `responses`), sync logic with `MockRegistryClient`, log shipper with a fake Elasticsearch, lexer, parser and translator (inputs and expected dicts).
- **Integration tests** (server side only, Django test `Client` plays the HTTP client): every endpoint is exercised with the role matrix (anonymous, regular user, other user, org member, team WRITE, org owner, admin, super admin) and asserts status code, redirect, rendered content and database effect. Use `setUpTestData` for fixtures and `setUp` per case.
- Registry integration tests: token endpoint with Basic auth, the JWT is decoded with the public key and its `access` claim is asserted. The events webhook is tested with real Distribution event JSON stored in `app/apps/registry/tests/fixtures/`.
- Every feature needs: success path, validation errors, permission matrix, duplicates and edge cases, and an `assertLogs` check for its key events.
- Run inside `app/`: `UKS_TEST_DB=ON python manage.py test --noinput`, coverage: `coverage run manage.py test && coverage report`. Target: >= 75% overall, CI fails under it. Every class has unit tests, the coverage report shows the gaps.
- No frontend tests. Templates are covered by integration tests (status 200 and key content). The only structure checks are `app/apps/core/tests/unit/test_url_map.py` (every route of 3.6 keeps its path and its URL name) and `app/apps/core/tests/unit/test_frontend_structure.py` (one folder per page, dialog and component with matching file names, every placeholder template exists) and `app/apps/core/tests/unit/test_architecture.py` (no import cycles between modules, models import no upper layer, `core` imports no app, the registry client side and `logquery` stay independent).
- End-to-end tests are not planned and will not be implemented. The Docker CLI behavior is verified by hand (REG-01 in the spike, REG-05 on the final stack) and every result is recorded in `docs/REGISTRY.md`.
- Initial testing means automated tests plus a manual check by the author, then cross-testing by another student after merge.

---

## 11. Git and GitHub process

### 11.1 Branches

- A new repository starts with a README commit on `main`, `develop` is created from it and both are protected at once. Everything else, the skeleton included, arrives through pull requests.
- `main`: releases only, protected, tagged `vX.Y.Z`. `develop`: integration, protected, default branch, must always work.
- `feature/<id>-<slug>` from `develop` (e.g. `feature/acc-01-super-admin-setup`), `bugfix/<id>-<slug>` from `develop`, `release/<x.y.z>` optional for stabilization, `hotfix/<slug>` from `main`.
- Regex (checked by CI): `^(feature|bugfix|hotfix|release)/[a-z0-9]+([._-][a-z0-9]+)*$`. The release PR from `develop` to `main` and the PR that merges a hotfix back from `main` into `develop` are exempt.
- One branch = one GitHub issue = one student. No direct pushes to `main` or `develop`, no force-push on shared branches.

### 11.2 Daily flow

1. Pick an issue of the current milestone, assign yourself, branch from the latest `develop`.
2. Commit small and often. Message: `type: short imperative subject` (types `feat`, `fix`, `refactor`, `test`, `docs`, `style`, `chore`, `ci`, `build`), lowercase, no trailing period.
3. Push, open a PR to `develop`, body contains `Closes #<issue>`, requirement IDs, tests added, screenshots for UI. Fill the PR template checklist.
4. CI green plus one approval from another student (rotation: S1 reviews S3, S2 reviews S1, S3 reviews S2; if that reviewer is unavailable, the third student reviews). Merge with a merge commit (no squash, keeps the branch history visible) and delete the branch.
5. After merge a different student runs the manual smoke checklist of the feature on `develop` (`manage.py seed_demo` gives ready data). A bug means: reopen the same issue (never a new one), branch `bugfix/<id>-<slug>`, PR as above.

### 11.3 Issues, milestones, releases

- Three milestones: **M1 Foundation (v0.1.0)**, **M2 Core features (v0.2.0)**, **M3 Final (v1.0.0)**. Milestones have no due dates, a milestone is done when 100% of its issues are closed.
- A GitHub Projects Kanban board is optional, milestones and issues are mandatory.
- One issue per task, title `[ACC-01] Super admin setup and forced password change`, all created on day one with owner, milestone and labels. Initial configuration issues (SKL-01, INF-\*) belong to M1. A release is not an issue: the board keeper makes it as below when a milestone reaches 100%.
- Labels: `feature`, `bug`, `infra`, `docs`, `test`, `bonus`, `size:<sp>` and `student:S1` to `student:S3` (the owner, readable in every list). Assignee = the owning student.
- Release: when a milestone is 100%, PR `develop` -> `main` titled `Release vX.Y.Z`, CI green, merge, annotated tag `vX.Y.Z` on `main`, GitHub Release with notes. The CD workflow publishes the image. At least as many versions as milestones.
- Responsibilities are spread equally: each student authors about a third of issues, PRs and reviews. The "board keeper" role (milestones, labels, release PR) rotates per milestone: M1 S3 (SKL-01), M2 S1, M3 S2.

### 11.4 Definition of Done (every task)

- [ ] Requirements of the task implemented, UI follows section 9.
- [ ] Unit and integration tests added, `manage.py test` green, coverage not lowered.
- [ ] Key events logged (8.2). No secrets in code or logs.
- [ ] Migrations included, `makemigrations --check` clean.
- [ ] README or docs updated if behavior or commands changed.
- [ ] PR reviewed, CI green, merged to `develop`, issue closed, cross-tested by another student.

---

## 12. CI/CD (GitHub Actions)

| Workflow | Trigger                                                                 | Jobs                                                                                                                                                                                                                                                                                                                                                                |
| -------- | ----------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `ci.yml` | pull request to `develop` or `main`, push to `develop`, `workflow_call` | `lint` (ruff, `manage.py check`, `makemigrations --check`, compose file check, `actionlint` on the workflows), `test` (`UKS_TEST_DB=ON`, coverage report as artifact), `docker-build` (build app image, no push), `stack` (start the Compose stack from `.env.example`, then `/health/` and a static file through nginx), `branch-name` (PRs only, regex from 11.1) |
| `cd.yml` | push to `main`, tags `v*.*.*`                                           | calls `ci.yml`, then `publish`: log in to Docker Hub, push `<user>/<APP_NAME>` tagged `latest` (from `main`), `sha-<short>`, and `X.Y.Z` on version tags. A tag must be `vX.Y.Z` and its commit on `main`                                                                                                                                                           |

- Python steps run with `working-directory: app`, the image is built with the context `./app`.
- Repository settings: variable `DOCKERHUB_USERNAME`, secret `DOCKERHUB_TOKEN`. Required status checks on `develop`: `lint`, `test`, `docker-build`, `branch-name`, `stack`. Same for `main`. Dependabot alerts are on, automatic security updates stay off.
- Tests need no containers (SQLite and fakes), as the course material allows.

---

## 14. Risks and decisions

### 14.1 Risks and fallbacks

| Risk                                                                                                       | Mitigation                                                                                                                                                                                                                      |
| ---------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Token auth through nginx fails on Docker Desktop (realm, `kid`, POST grant)                                | Spike in phase 0 (first part of REG-01, needs nothing else, runs in its own small compose file). Fallback realm `host.docker.internal`. Last resort: simulated push form on top of `MockRegistryClient` (keeps everything else) |
| Not enough RAM on the defense laptop                                                                       | ES heap 512 MB, Redis 128 MB, gunicorn 2 workers. Containers can be split over two machines with helper scripts                                                                                                                 |
| Merge conflicts in shared files (`settings`, `urls`, `base.html`, compose, nginx)                          | Ownership in 3.4, one section per app in shared files, small PRs, rebase on `develop` before opening a PR                                                                                                                       |
| Two PRs create the same migration number                                                                   | Only the owner changes an app's models. `makemigrations --check` in CI. Rebase and regenerate the later migration                                                                                                               |
| Elasticsearch is slow to start                                                                             | Healthcheck with retries, `ship_logs` retries, tests never need it                                                                                                                                                              |
| Schedule                                                                                                   | ANA-04 (query builder) is dropped first, then the bonus (STAR-01), then the closing tasks (TST-01 quality pass, DOC-01 defense preparation) shrink to a checklist                                                               |
| The Docker CLI behaves differently on another OS, image store or host name (token flow, insecure registry) | The matrix of 6.5 is checked in the spike on every OS the team uses and repeated by hand on the final stack (REG-05), unsupported commands are documented                                                                       |

### 14.2 Decisions on ambiguous points

| #   | Point                             | Decision                                                                                                                                                             |
| --- | --------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A1  | Badges                            | Two independent flags, a publisher may have none, one or both                                                                                                        |
| A2  | Org members and private org repos | Membership alone gives no access to private repos. Access comes from ownership, being the creator, or a team grant. Public org repos are visible to everyone         |
| A3  | Admins and personal repos or orgs | Admins cannot create them, they work with official repositories. For the same reason only role `USER` accounts can own, join, star or carry badges (4.1 constraints) |
| A4  | Deactivating an organization      | Permanent delete (members, teams, repositories, organization)                                                                                                        |
| A5  | Push before create                | The repository must be created in the app first, push to an unknown repository is denied                                                                             |
| A6  | `read+write`                      | Push and delete tags                                                                                                                                                 |
| A7  | Creator of an org repository      | The creator gets ADMIN on it while still a member                                                                                                                    |
| A8  | Badges on organizations           | Organizations carry the two badge flags too, admins manage them in a second list (FR-ADM-3)                                                                          |
