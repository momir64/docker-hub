# Project structure

Companion of [SPECIFICATION.md](SPECIFICATION.md) (3.4 and 3.7). The whole tree below exists from the first commit (task SKL-01, the placeholders are hello-world files), so nobody has to decide where a file goes later: every file or folder has an owning task, and a new file is added only at a place described here. The frontend is described in [FRONTEND.md](FRONTEND.md).

Paths in the specification, the tasks and this document are written from the repository root (`app/apps/accounts/models.py`). Python imports start at `app/` (`apps.accounts.models`, `config.settings.base`). Run Django commands inside `app/` (`cd app`, then `python manage.py test`), run Compose commands at the root.

## 1. Parts of the project

The root has one folder for every container whose files we write, named like its Compose service. Containers that run a stock image with only environment and volumes (`db`, `cache`, `elasticsearch`) need no folder, and `log-shipper` runs the `app` image with another command.

| Part | Folder | What lives here | Owner |
|---|---|---|---|
| Django service `app` (also `log-shipper`) | `app/` | everything we code and the image that runs it: `config/`, `apps/`, `frontend/`, `Dockerfile`, `entrypoint.sh`, requirements, tool configuration | per folder, section 5 |
| Reverse proxy `nginx` | `nginx/` | `nginx.conf` | Student 3 (INF-02), Student 2 for the `/v2/` block (REG-02) |
| Registry `registry` | `registry/` | `config.yml` of the Distribution registry (a template), `entrypoint.sh` that fills it from the environment | Student 2 (REG-02) |
| Stack | `docker-compose.yml`, `.env.example`, `secrets/` | services, networks, volumes, configuration of all containers | Student 3 (INF-02) |
| Pipelines | `.github/` | CI and CD workflows, issue and pull request templates (GitHub requires them at the root). | Student 3 (SKL-01, INF-00, INF-03) |
| Scripts | `scripts/` | stand-alone helpers that drive the whole stack from outside (the registry spike) | Student 2 |
| Documentation | `docs/` | the specification, this document, the frontend plan, the diagrams in `uml/` and the documents the tasks write (REGISTRY, TESTING, ARCHITECTURE, DEMO) | Student 3 (DOC-01), each task for its own document |
| Runtime data | `secrets/`, `logs/`, `registry_keys/`, `media/`, `staticfiles/` | generated at run time, git-ignored (only `secrets/.gitkeep` is committed so the bind mount exists) | - |

Why it is split this way:

- The build context of the image is `app/`, so a change in `nginx/`, `registry/`, `docs/` or the workflows never invalidates the layers of the app image, and CI runs the Python checks inside `app/`.
- Inside `app/` there are three layers. `config/` wires the project (settings, root routes), `apps/` holds the domain and the use cases (the seven Django apps), `frontend/` holds everything the browser receives. `config` may import the apps, the apps never import `config`.
- The folder `registry/` at the root is the configuration of the registry container. The Django app that talks to it is `app/apps/registry/`. They share a word because they share a subject, they have nothing else in common.
- A second Python service (a separate worker, for example) would get its own folder next to `app/`, nothing has to move.

## 2. Tree

Files of the same folder are on one line. `__init__.py` files are not listed, `fixtures/` holds the registry event JSON of REG-04.

```
docker-hub/
  app/                 the Django project, one image (services app and log-shipper)
    Dockerfile  entrypoint.sh  .dockerignore  manage.py  requirements.txt  requirements-dev.txt  pyproject.toml  .coveragerc
    config/  settings/(base.py test.py prod.py)  urls.py  wsgi.py  wiring.py  staticfiles.py
    apps/
      core/
        apps.py  badges.py  cache.py  context_processors.py  dialogs.py  fields.py  json_logging.py  middleware.py  namespaces.py  placeholders.py  urls.py
        management/commands/  seed_demo.py  wait_for_db.py
        templatetags/  ui.py
        views/  errors.py  health.py  home.py  style_guide.py
        tests/  unit/  integration/
      accounts/
        apps.py  backends.py  badges.py  managers.py  middleware.py  models.py  permissions.py  services.py  urls.py
        forms/  admins.py  auth.py  password.py  profile.py  users.py
        management/commands/  setup_super_admin.py
        views/  admins.py  auth.py  password.py  profile.py  users.py
        tests/  unit/  integration/  factories.py
      organizations/
        apps.py  managers.py  models.py  permissions.py  services.py  urls.py
        forms/  members.py  organizations.py  teams.py
        views/  badges.py  members.py  organizations.py  teams.py
        tests/  unit/  integration/  factories.py
      repositories/
        access.py  apps.py  commands.py  enums.py  lookups.py  managers.py  models.py  services.py  urls.py
        forms/  repositories.py  tags.py
        views/  official.py  repositories.py  stars.py  tags.py  users.py
        tests/  unit/  integration/  factories.py
      registry/
        apps.py  client.py  exceptions.py  http_client.py  keys.py  middleware.py  mock_client.py  scopes.py  sync.py  tokens.py  urls.py
        management/commands/  generate_registry_keys.py  sync_registry.py
        views/  events.py  token.py
        tests/  unit/  integration/  fixtures/
      explore/
        apps.py  search.py  signals.py  urls.py
        forms/  search.py
        views/  search.py
        tests/  unit/  integration/
      analytics/
        apps.py  elastic.py  fake_elastic.py  mapping.py  models.py  search.py  shipper.py  urls.py
        forms/  search.py
        logquery/  errors.py  examples.py  lexer.py  parser.py  translator.py
        management/commands/  init_elasticsearch.py  ship_logs.py
        views/  search.py
        tests/  unit/  integration/  factories.py
    frontend/
      core/
        home/
        style_guide/
          sample_actions/
          sample_dialog/
      accounts/
        admin_list/
          admin_create/
        login/
        password_change/
        profile/
          profile_edit/
        register/
        user_search/
          user_list/
      explore/
        search/
      repositories/
        detail/
          detail_badges/
          settings/
            delete/  (dialog)
          tags/
            tag_delete/  (dialog)
            tags_list/
        mine/
          create/
          mine_list/
        official_list/
          official_cards/
          official_create/
        user/
          user_badges/
      organizations/
        admin_list/
          organization_list/
        detail/
          members/
            member_remove/  (dialog)
          settings/
            deactivate/  (dialog)
          teams/
            team_create/
            team_detail/
              team_delete/  (dialog)
              team_edit/
        list/
          create/
      analytics/
        search/
          query_builder/  (component)
      common/
        layout/  base.html  dialog_page.html  dialog_fragment.html
        errors/  403.html  404.html  500.html  503.html
        components/  sidebar  messages  page_title  card  form  pagination  empty_state  badge  org_avatar  repo_card  confirm_delete  copy_command  table_toolbar  badge_switches
        assets/  css/(tokens.css base.css buttons.css tables.css messages.css)  js/(app.js dialogs.js)  vendor/  img/
  nginx/               the nginx container: nginx.conf
  registry/            the registry container: config.yml, entrypoint.sh (REG-02)
  scripts/             registry_spike/(registry_spike.py, docker-compose.yml from REG-01)
  docs/                SPECIFICATION.md  STRUCTURE.md  FRONTEND.md  uml/  and, once their tasks write them, TESTING.md REGISTRY.md ARCHITECTURE.md DEMO.md
  .github/             workflows/(ci.yml cd.yml)  ISSUE_TEMPLATE/task.md  pull_request_template.md
  docker-compose.yml  .env.example  .gitignore  .gitattributes  README.md
  secrets/             git-ignored contents, bind-mounted into app
```

## 3. Layers inside an app

```
request -> urls -> views -> forms (validate input) -> services (use cases) -> models and managers (data)
                     \-> permissions.py / access.py (who may)
```

| Layer | Files (inside `app/apps/<app>/`) | Rule |
|---|---|---|
| Data | `models.py`, `managers.py` | Fields, constraints, queryset helpers. No request, no HTTP, no business-event logging. Reads that more than one place needs are queryset methods. |
| Use cases | `services.py` (and `access.py`, `sync.py`, `tokens.py` where the spec names them) | One function per use case with plain arguments, the acting user passed explicitly. Transactions, writes, the business-event log line and the domain exceptions live here. Anything that changes data goes through a service. |
| Input | `forms/<area>.py` | Validation and cleaning of what the user typed. A form never contains a rule another caller needs, that belongs in a service. |
| Interface | `views/<area>.py`, `urls.py` | Thin: check permission with the decorators or mixins, build the form, call the service, translate exceptions into messages or status codes, pick the template. No queries beyond one queryset call. |
| Presentation | `app/frontend/` | Templates show what the view gives them. No queries, no business rules. One folder per feature (named like the app) plus `common/`. |
| Rules between apps | spec 3.4 and 3.5, checked by `test_architecture.py` | Checked by module, not by app. `models.py`, `managers.py` and `enums.py` import no upper layer. Services may call down (`organizations.services` to `repositories.services` to `registry.client`), no import cycles. `core` imports no app. The registry client side and `logquery` stay independent. Always `from apps.<app> import ...`. |

`views/` and `forms/` are packages with one module per feature area, named after the area (`views/members.py`, `forms/members.py`). The area is the unit of a task, so two tasks of one app rarely edit the same file. Services stay one module per app because they are short and call each other.

## 4. Where does it go?

| I need to add | It goes to | Not to |
|---|---|---|
| A business rule or an operation that changes data | `app/apps/<app>/services.py` | a view, a form, a template |
| A reusable read query | a method of the queryset or manager in `app/apps/<app>/managers.py` | a view |
| Who may do something | `app/apps/accounts/permissions.py` (roles), `app/apps/repositories/access.py` (repositories), `app/apps/organizations/permissions.py` (organizations) | scattered `if` statements |
| A route | the existing entry of `app/apps/<app>/urls.py` (spec 3.6), the view class is already in its module | a new URL name |
| A page | `app/frontend/<feature>/<page>/<page>.html`, a subpage inside the folder of its parent page | `app/apps/<app>/templates/` (apps have no templates) |
| A confirmation step | a folder inside the page that opens it, for example `app/frontend/repositories/detail/tags/tag_delete/` | a page, a separate `dialogs/` tree |
| A block that two pages use | `app/frontend/common/components/<name>/` | copy and paste |
| A block that only one page uses | a folder inside that page | `common/` |
| An enum that a model and a service both need | `enums.py` of the app (`app/apps/repositories/enums.py`) | the module that uses it, that creates an import cycle |
| A mock or fake of an external system | next to the real client in its own module (`app/apps/registry/mock_client.py`, `app/apps/analytics/fake_elastic.py`) | inside the real client module |
| CSS used by one page | `<page>.css` next to its template, selectors start with the page scope class | `app.css` |
| CSS used by two or more pages | the matching file in `app/frontend/common/assets/css/` (`base`, `buttons`, `tables`, `messages`) | page files |
| JavaScript of one page | `<page>.js` next to its template | inline `<script>` |
| A setting | `app/config/settings/base.py` (all modes), `test.py` or `prod.py` (one mode), read from the environment | hard-coded values |
| A new environment variable | `.env.example`, spec 3.3, `app/config/settings/` | code that reads it in other places |
| A management command | `app/apps/<app>/management/commands/<name>.py` of the app it belongs to | `scripts/` |
| A helper that needs no Django (drives the stack from outside) | `scripts/` | an app |
| A test | `app/apps/<app>/tests/unit/test_<module>.py` or `tests/integration/test_<views module>.py`, factories in `tests/factories.py` | a top-level `tests/` folder |
| A Python dependency | `app/requirements.txt` or `app/requirements-dev.txt`, pinned | the Dockerfile |
| Nginx or registry configuration | `nginx/nginx.conf`, `registry/config.yml` | `app/` |
| A new container with our own files | a new folder at the root named like its Compose service | `app/` |
| A document | `docs/` | the repository root |
| A workflow | `.github/workflows/` | - |

## 5. Module map

Every file below exists in the skeleton as a placeholder: an empty module, a view class that answers `501 Not implemented` with a hello-world page, or a no-op command. The task in the last column fills it. Student 1 writes the UI files of `core` (`templatetags/ui.py`, `dialogs.py`, `views/home.py`, `views/style_guide.py`, `views/errors.py`, UI-01) and the star code of `repositories` (STAR-01), Student 2 the `/v2/` block of `nginx.conf` and the `registry` service of compose (REG-02), although those files belong to other owners (spec 3.4).

### app/apps/core/ (Student 3, UI files Student 1)

Shared base: placeholders, health, name-space rules, badges helper, cache helper, logging, template tags, shared commands.

| File | Contents | Task |
|---|---|---|
| `apps.py, urls.py` | app config and the routes of spec 3.6, final from the skeleton | SKL-01 |
| `views/home.py` | views `HomeView` | UI-01 |
| `views/style_guide.py` | views `StyleGuideView`, `SampleDialogView` | UI-01 |
| `namespaces.py` | name rules and is_name_taken (spec 4.2) | SKL-01 |
| `badges.py` | Badge enum and badges_for (spec 3.5) | SKL-01 |
| `cache.py` | get_or_set_versioned and bump_version (spec 8.3) | SKL-01 |
| `json_logging.py` | JsonFormatter and the LOGGING settings helpers | LOG-01 |
| `middleware.py` | RequestLoggingMiddleware | LOG-01 |
| `context_processors.py` | REGISTRY_PUBLIC_HOST for templates | SKL-01 |
| `dialogs.py` | DialogMixin: full page or modal fragment | UI-01 |
| `fields.py` | MultilineField: a form field for text of several lines | ORG-01 |
| `templatetags/ui.py` | icon and badges template tags | UI-01 |
| `views/errors.py` | handler403, csrf_failure, handler404, handler500 | UI-01 |
| `management/commands/wait_for_db.py` | wait until the database answers | INF-01 |
| `management/commands/seed_demo.py` | repeatable demo data | DEMO-01 |
| `tests/unit/, tests/integration/` | one `test_<module>.py` per module under test | every task |

### app/apps/accounts/ (Student 1)

User model, roles, permissions, login backend, setup command, profile, administrators, user badges.

| File | Contents | Task |
|---|---|---|
| `apps.py, urls.py` | app config and the routes of spec 3.6, final from the skeleton | SKL-01 |
| `views/auth.py` | views `RegisterView`, `LoginView`, `LogoutView` | ACC-02 |
| `views/password.py` | views `PasswordChangeView` | ACC-01 |
| `views/profile.py` | views `ProfileView`, `ProfileEditView` | ACC-03 |
| `views/admins.py` | views `AdminListView`, `AdminCreateView` | ACC-03 |
| `views/users.py` | views `UserSearchView`, `UserBadgesView`, and `BadgeSwitchView`, the base of the badge views of users and organizations | ACC-04 |
| `models.py` | User, Role, PublisherBadges | SKL-01 |
| `managers.py` | UserManager | SKL-01 |
| `permissions.py` | role decorators and mixins | SKL-01 |
| `middleware.py` | ForcePasswordChangeMiddleware | ACC-01 |
| `backends.py` | username or email login backend | ACC-02 |
| `services.py` | registration, profile and administrator operations | ACC-02 |
| `badges.py` | set_badge | ACC-04 |
| `forms/password.py` | password change form | ACC-01 |
| `forms/auth.py` | registration and login forms | ACC-02 |
| `forms/profile.py` | profile form | ACC-03 |
| `forms/admins.py` | administrator form | ACC-03 |
| `forms/users.py` | user search form and the form of a badge switch | ACC-04 |
| `management/commands/setup_super_admin.py` | create the super admin once | ACC-01 |
| `tests/factories.py` | factory_boy factories of the models | SKL-01 |
| `tests/unit/, tests/integration/` | one `test_<module>.py` per module under test | every task |

### app/apps/organizations/ (Student 1)

Organizations, members, teams, team permissions, organization badges.

| File | Contents | Task |
|---|---|---|
| `apps.py, urls.py` | app config and the routes of spec 3.6, final from the skeleton | SKL-01 |
| `views/organizations.py` | views `OrganizationListView`, `OrganizationCreateView`, `OrganizationDetailView`, `OrganizationSettingsView`, `OrganizationDeactivateView` | ORG-01, ORG-05 |
| `views/badges.py` | views `OrganizationAdminListView`, `OrganizationBadgesView` | ACC-04 |
| `views/members.py` | views `MemberListView`, `MemberAddView`, `MemberRemoveView` | ORG-02 |
| `views/teams.py` | views `TeamListView`, `TeamCreateView`, `TeamDetailView`, `TeamEditView`, `TeamDeleteView`, `TeamMemberAddView`, `TeamMemberRemoveView`, `TeamPermissionSetView` | ORG-03, ORG-04 |
| `models.py` | Organization, Membership, Team, TeamMembership | SKL-01 |
| `managers.py` | OrganizationManager.create_with_owner | SKL-01 |
| `permissions.py` | member and owner checks, denied-action logging | ORG-01 |
| `services.py` | organization, member, team and permission operations | ORG-01 |
| `forms/organizations.py` | create and settings forms, search form of the admin list | ORG-01, ACC-04 |
| `forms/members.py` | member search form | ORG-02 |
| `forms/teams.py` | team form | ORG-03 |
| `tests/factories.py` | factory_boy factories of the models | SKL-01 |
| `tests/unit/, tests/integration/` | one `test_<module>.py` per module under test | every task |

### app/apps/repositories/ (Student 2)

Repositories, tags, stars, official repositories, access rules, repository services.

| File | Contents | Task |
|---|---|---|
| `apps.py, urls.py` | app config and the routes of spec 3.6, final from the skeleton | SKL-01 |
| `views/repositories.py` | views `RepositoryHomeView`, `RepositoryCreateView`, `RepositoryDetailView`, `RepositorySettingsView`, `RepositoryDeleteView` | REP-02, REP-03, REP-05, REP-06 |
| `views/official.py` | views `OfficialListView`, `OfficialCreateView` | REP-06 |
| `views/tags.py` | views `RepositoryTagsView`, `TagDeleteView` | REP-04, REP-06 |
| `views/stars.py` | views `RepositoryStarView` | STAR-01 |
| `views/users.py` | views `UserPageView` | REP-07 |
| `enums.py` | Visibility and AccessLevel, imported by models.py and access.py so the two never import each other | SKL-01 |
| `models.py` | Repository, Tag, Star, TeamRepositoryPermission | SKL-01 |
| `managers.py` | RepositoryQuerySet, TagQuerySet | SKL-01, REP-04 |
| `access.py` | AccessLevel, get_access, visible_to, require_access | REP-01 |
| `lookups.py` | repository lookup from URL arguments | REP-03 |
| `commands.py` | Docker CLI commands shown on the repository page | REP-03 |
| `services.py` | repository, tag and star operations | REP-02 |
| `forms/repositories.py` | create and settings forms | REP-02 |
| `forms/tags.py` | tag sort and filter form | REP-04 |
| `tests/factories.py` | factory_boy factories of the models | SKL-01 |
| `tests/unit/, tests/integration/` | one `test_<module>.py` per module under test | every task |

### app/apps/registry/ (Student 2)

Registry client, token endpoint, events webhook, tag sync, signing keys.

| File | Contents | Task |
|---|---|---|
| `apps.py, urls.py` | app config and the routes of spec 3.6, final from the skeleton | SKL-01 |
| `views/token.py` | views `TokenView` | REG-03 |
| `views/events.py` | views `EventsView` | REG-04 |
| `exceptions.py` | RegistryError, RegistryUnavailable, RegistryNotFound | REG-01 |
| `client.py` | RegistryClient and TagInfo (the contract), get_registry_client | REG-01 |
| `mock_client.py` | MockRegistryClient for tests and demo data | REG-01 |
| `http_client.py` | HttpRegistryClient | REG-01 |
| `keys.py` | signing key, certificate, key ID (`kid`) | REG-02 |
| `scopes.py` | scope parser and name resolution | REG-03 |
| `tokens.py` | RS256 token signer and internal token | REG-03 |
| `sync.py` | sync_repository | REG-04 |
| `middleware.py` | RegistryUnavailableMiddleware | REG-05 |
| `management/commands/generate_registry_keys.py` | create keys if missing | REG-02 |
| `management/commands/sync_registry.py` | resync tags from the registry | REG-04 |
| `tests/fixtures/` | real Distribution event JSON | REG-04 |
| `tests/unit/, tests/integration/` | one `test_<module>.py` per module under test | every task |

### app/apps/explore/ (Student 1)

Public search and relevance.

| File | Contents | Task |
|---|---|---|
| `apps.py, urls.py` | app config and the routes of spec 3.6, final from the skeleton | SKL-01 |
| `views/search.py` | views `SearchView` | EXP-01 |
| `search.py` | search_repositories and relevance score (spec 5.1) | EXP-01 |
| `signals.py` | bump_version('explore') on changes | EXP-01 |
| `forms/search.py` | search and badge filter form | EXP-01 |
| `tests/unit/, tests/integration/` | one `test_<module>.py` per module under test | every task |

### app/apps/analytics/ (Student 3)

Log shipping, Elasticsearch client, log query language, analytics page.

| File | Contents | Task |
|---|---|---|
| `apps.py, urls.py` | app config and the routes of spec 3.6, final from the skeleton | SKL-01 |
| `views/search.py` | views `SearchView` | ANA-03 |
| `models.py` | ShippingCheckpoint | SKL-01 |
| `elastic.py` | get_client | ANA-02 |
| `fake_elastic.py` | FakeElasticsearch for tests | ANA-02 |
| `mapping.py` | index mapping and ensure_index | ANA-02 |
| `shipper.py` | LogShipper | ANA-02 |
| `search.py` | run a search and page the results | ANA-03 |
| `forms/search.py` | simple and advanced search forms | ANA-03 |
| `logquery/errors.py` | QuerySyntaxError | ANA-01 |
| `logquery/lexer.py` | tokens with positions | ANA-01 |
| `logquery/parser.py` | recursive descent parser, AST | ANA-01 |
| `logquery/translator.py` | AST to Elasticsearch query | ANA-01 |
| `logquery/examples.py` | query examples for tests and help | ANA-01 |
| `management/commands/ship_logs.py` | ship new log lines | ANA-02 |
| `management/commands/init_elasticsearch.py` | create the index | ANA-02 |
| `tests/factories.py` | factory_boy factories of the models | SKL-01 |
| `tests/unit/, tests/integration/` | one `test_<module>.py` per module under test | every task |

### app/config/ (Student 3)

| File | Contents | Task |
|---|---|---|
| `settings/base.py` | everything common: apps, middleware, templates pointing at `frontend/`, static files, media | SKL-01, INF-01 |
| `settings/test.py` | `UKS_TEST_DB=ON`: SQLite, local-memory cache, fast password hasher | SKL-01 |
| `settings/prod.py` | `UKS_TEST_DB=OFF`: PostgreSQL, Redis, production flags | INF-01 |
| `urls.py` | includes the seven app route files, error handlers | SKL-01, UI-01 |
| `staticfiles.py` | static files app config that leaves the `.html` templates of `frontend/` out of `collectstatic` | SKL-01 |
| `wsgi.py` | gunicorn entry point | SKL-01 |
| `wiring.py` | picks the settings module from `UKS_TEST_DB`, used by `manage.py` and `wsgi.py` | INF-01 |

### app/ root files (Student 3)

| File | Contents | Task |
|---|---|---|
| `Dockerfile` | the image of the `app` and `log-shipper` services | SKL-01, INF-01 |
| `entrypoint.sh` | init steps before gunicorn (wait for the database, migrate, collectstatic, keys, super admin) | INF-01 |
| `requirements.txt`, `requirements-dev.txt` | pinned dependencies | SKL-01, INF-01 |
| `pyproject.toml`, `.coveragerc` | ruff and coverage configuration | SKL-01, INF-01 |
| `manage.py` | runs Django commands with the settings `wiring.py` picks | SKL-01 |

## 6. Naming

- Python: `snake_case` modules, one noun per module (`members.py`), classes in `CamelCase` ending in `View`, `Form` or `Config`, services as verb phrases (`add_member`).
- Templates, CSS and JS: the folder name is the file name (`login/login.html`, `login.css`, `login.js`), the folder name is the URL name (`accounts:login` is `accounts/login/`), a subpage or dialog is a folder inside its parent page. Names are `snake_case`.
- Scope classes: pages `page-<app>-<page>`, dialogs `dialog-<app>-<name>`, components `c-<name>`. Hyphens in the class, underscores in the folder.
- Tests: `test_<module under test>.py`, test classes `<Thing>Tests`, factories `<Model>Factory`.
- Root folders are named like the Compose service they belong to.
- Branches `feature/<task id>-<slug>` (spec 11.1), commits `type: subject` (spec 11.2).
- Modules never share a name with the standard library (`json_logging.py`, not `logging.py`).

## 7. Changing the structure

The tree is a default, not a law. It was drawn before any feature existed, so some of it will turn out to be wrong. When a task shows that a file or folder belongs elsewhere, do not work around it and do not add a file 'somewhere':

1. Say it in the team chat, it takes two minutes.
2. Move it in a small pull request of its own (`refactor: move X to Y`) that also updates this document, [FRONTEND.md](FRONTEND.md) if it is a template, and the placeholders that point at it.
3. The guard tests of section 8 tell you what else breaks. Change a guard test only when its rule is the thing that was wrong, and say so in the pull request.

The board keeper schedules a 30 minute structure review at the end of every milestone.

## 8. Checks that keep the structure honest

- `app/apps/core/tests/unit/test_url_map.py` checks the path and the URL name of every route of spec 3.6, so a route cannot be renamed, moved or removed by accident.
- `app/apps/core/tests/unit/test_frontend_structure.py` checks that every page, dialog and component file sits in its own folder with the same name, that every `.css` and `.js` has its `.html` next to it, and that the template of every placeholder view exists.
- `app/apps/core/tests/unit/test_architecture.py` parses the imports of every module: no cycles between modules, `models.py`, `managers.py` and `enums.py` import no service, view, form or permission module, `core` imports no other app, the registry client side imports no other app, `logquery` imports no Django.
- `app/apps/core/placeholders.py` (`PlaceholderView`) disappears from the views as the tasks land. When no view uses it any more, TST-01 deletes the module and the checks that mention it.
