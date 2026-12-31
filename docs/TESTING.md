# Testing

Run everything from `app/`:

```
ruff check .
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
coverage run manage.py test
coverage report
```

CI runs these checks on every pull request and fails when the coverage is under 75%. It also builds the app image and checks the compose file and the workflows.

Tests use SQLite, a local-memory cache and a fast password hasher, so they need no containers.

## Where tests go

- `apps/<app>/tests/unit/test_<module>.py` for one module in isolation.
- `apps/<app>/tests/integration/test_<views module>.py` for requests through the Django test client.
- `apps/<app>/tests/factories.py` for the factories of the app's models.

## Examples to copy from

- Model rules: `apps/repositories/tests/unit/test_models.py`
- Access per role and log assertions: `apps/accounts/tests/unit/test_permissions.py`
- A request through the test client: `apps/core/tests/integration/test_health.py`
