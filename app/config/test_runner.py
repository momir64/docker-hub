import logging

from django.test.runner import DiscoverRunner


class QuietLogsRunner(DiscoverRunner):
    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        logging.getLogger().handlers = [logging.NullHandler()]
