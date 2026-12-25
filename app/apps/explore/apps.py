from importlib import import_module

from django.apps import AppConfig


class ExploreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.explore"

    def ready(self):
        import_module("apps.explore.signals")
