import os

from django.core.wsgi import get_wsgi_application

from config.wiring import settings_module

os.environ.setdefault("DJANGO_SETTINGS_MODULE", settings_module(default="OFF"))

application = get_wsgi_application()
