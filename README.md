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

## Super admin

With `docker compose up` the only super admin is created on start. For a local run, create it after the migrations from the `app` directory:

```
python manage.py setup_super_admin
```

The command generates a password and writes it to a file. It never prints or logs the password, and running it again changes nothing. With Docker the account stays in the database volume, so a new clone on the same machine writes no new password file. `docker compose down -v` deletes the data, and the next start creates the account again. The username, email and file are set with `SUPER_ADMIN_USERNAME`, `SUPER_ADMIN_EMAIL` and `SUPER_ADMIN_PASSWORD_FILE`.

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
