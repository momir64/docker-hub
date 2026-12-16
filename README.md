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

On Linux and macOS, use `source .venv/bin/activate`. Alternatively, run `docker compose up --build` from the project root. The application is available at http://localhost:8000.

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

Branch from `develop` (for example `feature/acc-01-super-admin-setup`) and open a pull request back into it. One review is required. `main` holds releases only. Commit messages follow `type: subject`, for example `fix: handle empty tag list`.
