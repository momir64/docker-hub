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

On Linux and macOS, use `source .venv/bin/activate`. Alternatively, run `docker compose up --build` from the project root, which also migrates the database and creates the super admin. The application is available at http://localhost:8000.

## Super admin

With `docker compose up` the only super admin is created on start. For a local run, create it after the migrations from the `app` directory:

```
python manage.py setup_super_admin
```

The command generates a password and writes it to a file. It never prints or logs the password, and running it again changes nothing. The username, email and file are set with `SUPER_ADMIN_USERNAME`, `SUPER_ADMIN_EMAIL` and `SUPER_ADMIN_PASSWORD_FILE`.

- Local run: `app/secrets/superadmin_password.txt`
- Docker: `/app/secrets/superadmin_password.txt` in the container, `./secrets/superadmin_password.txt` on the host when that folder is mounted

If the file is not visible on the host, read it from the container:

```
docker compose exec app cat /app/secrets/superadmin_password.txt
```

The super admin must choose a new password at the first login, before using anything else.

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
