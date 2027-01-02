# DockerHub

A simplified version of Docker Hub, developed as a course project with Django, PostgreSQL, Redis, Nginx, Elasticsearch and a self-hosted Distribution registry.

The project is at an early stage and most pages are still placeholders.

## Running locally

With Python 3.12, from the `app` directory:

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
python manage.py migrate
python manage.py runserver
```

On Linux and macOS, use `source .venv/bin/activate`. The application is available at http://localhost:8000.

## Running with Docker

From the project root:

```
cp .env.example .env
docker compose up --build
```

This runs the application with PostgreSQL, Redis, nginx and the image registry, migrates the database and creates the registry signing keys and the super admin. The application is available at http://localhost:8080. Only this computer can reach it, to open it to the network set `HTTP_BIND=0.0.0.0` in `.env`. On Linux, if `id -u` is not 1000, run `sudo chown 1000 secrets` first, so the container can write there.

Compose does not notice a change of `nginx/nginx.conf`. After pulling one into a running stack, run `docker compose restart nginx`.

Push and pull images with the account of the application:

```
docker login localhost:8080
docker pull busybox
docker tag busybox localhost:8080/<username>/busybox
docker push localhost:8080/<username>/busybox
docker pull localhost:8080/<username>/busybox
```

An account that must change its password, such as a new admin, has to do that on the website before `docker login` works.

The registry reports every push and delete to the application, which then updates the tags. If the two ever differ, for example after the registry was restarted while the application was down, read the tags again. Without `--repository` it does so for all repositories:

```
docker compose exec app python manage.py sync_registry --repository <username>/busybox
```

To run the released image instead of building it, pull it first:

```
git checkout main
cp .env.example .env
docker compose pull
docker compose up --no-build
```

If the Docker Hub repository is private, run `docker login` before pulling. Keep `--build` when you want to run your own code, without it Compose may download and run the released image.

## Super admin

With `docker compose up` the only super admin is created on start. For a local run, create it after the migrations from the `app` directory:

```
python manage.py setup_super_admin
```

The command generates a password and writes it to a file. It never prints or logs the password, and running it again changes nothing. With Docker the account stays in the database volume, so a new clone on the same machine writes no new password file. `docker compose down -v` deletes the data, and the next start creates the account again. The username, email and file are set with `SUPER_ADMIN_USERNAME`, `SUPER_ADMIN_EMAIL` and `SUPER_ADMIN_PASSWORD_FILE`. The username must have 4 to 30 letters and digits and the email must be valid, otherwise the command fails and the container does not start.

- Local run: `app/secrets/superadmin_password.txt`
- Docker: `/app/secrets/superadmin_password.txt` in the container, `./secrets/superadmin_password.txt` on the host when that folder is mounted

If the file is not visible on the host, read it from the container:

```
docker compose exec app cat /app/secrets/superadmin_password.txt
```

The super admin must choose a new password at the first login, before using anything else.

## Demo data

For manual testing and the demo, run `python manage.py seed_demo` from the `app` directory, or `docker compose exec app python manage.py seed_demo` with Docker. It creates accounts, organizations, teams, repositories, tags and stars, and prints the accounts with their shared password. Only the five named accounts can sign in, the others are there so that lists have more than one page. Running it again adds what is missing and resets changed demo passwords, but keeps your other changes, such as a repository's visibility or a team's permission. `--reset` starts over: it removes the demo accounts, everything they own (including what you made while signed in as one of them) and the demo official repositories, then loads the demo data fresh. The password is public in this repository, so load the data only where nobody else can reach the application.

## Tests

From the `app` directory:

```
python manage.py test
ruff check .
```

## Project layout

- `app/` - Django project
- `nginx/` - reverse proxy configuration
- `registry/` - registry configuration
- `scripts/` - standalone tools
- `docs/` - specification, structure and frontend plan, diagrams

## Contributing

Branch from `develop` (for example `feature/acc-01-super-admin-setup`) and open a pull request back into it. Branch names start with `feature/`, `bugfix/`, `hotfix/` or `release/` followed by lowercase letters and digits, optionally separated by `-`, `.` or `_`. CI rejects other names. One review is required. `main` holds releases only. Commit messages follow `type: subject`, for example `fix: handle empty tag list`.

## Releasing

A push to `main` or of a `vX.Y.Z` tag runs the checks and then publishes the image to Docker Hub as `<user>/dockerhub`. A push to `main` tags it `latest` and `sha-<short>`, a version tag tags it `X.Y.Z` and `sha-<short>`. A tag that is not `vX.Y.Z`, or whose commit is not on `main`, publishes nothing.

### Setup, once

1. In Docker Home, open Account settings from your avatar, then Personal access tokens, and generate a token with the Repo Read & Write permission.
2. In the GitHub repository, open Settings, Secrets and variables, Actions. Add the variable `DOCKERHUB_USERNAME` (the Docker Hub account) and the secret `DOCKERHUB_TOKEN` (the token).

Compose runs `uksuks/dockerhub` by default. With another account, set `APP_IMAGE` in `.env`.

### Cutting a release

1. Close every issue of the milestone.
2. Open a pull request from `develop` to `main` titled `Release vX.Y.Z` and merge it with a merge commit once it is approved and green. This publishes `latest`.
3. When that `cd` run has passed, tag the merged commit and push the tag, which publishes `X.Y.Z`:

```
git fetch origin
git tag -a vX.Y.Z -m "Release vX.Y.Z" origin/main
git push origin vX.Y.Z
```

4. When the run of the tag has passed, create the GitHub Release with notes:

```
gh release create vX.Y.Z --verify-tag --generate-notes
```

### Rolling back

Database migrations of the newer release stay applied. If the older one cannot work with them, reverse them before switching, while the newer image still runs, with `docker compose exec app python manage.py migrate <app> <number>`.

Then check out the earlier release's tag, so Compose and nginx match the image, set `APP_IMAGE=uksuks/dockerhub:X.Y.Z` in `.env` and recreate the containers:

```
git checkout vX.Y.Z
docker compose pull app
docker compose up -d --no-build --force-recreate
```

To repair `latest`, fix the problem on a `hotfix/` branch from `main`, release it as the next patch version and merge `main` back into `develop`.
