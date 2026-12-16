from django.contrib.staticfiles.apps import StaticFilesConfig


class FrontendStaticFilesConfig(StaticFilesConfig):
    ignore_patterns = [*StaticFilesConfig.ignore_patterns, "*.html"]
