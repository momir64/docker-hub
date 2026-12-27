import time

from django.core.management.base import BaseCommand, CommandError
from django.db.utils import OperationalError
from django.db import connection


class Command(BaseCommand):
    help = "Wait until the database accepts connections."

    def add_arguments(self, parser):
        parser.add_argument("--timeout", type=float, default=60, help="seconds to keep trying")
        parser.add_argument("--interval", type=float, default=1, help="seconds between two attempts")

    def handle(self, *args, timeout, interval, **options):
        deadline = time.monotonic() + timeout
        while True:
            try:
                connection.ensure_connection()
                break
            except OperationalError as error:
                if time.monotonic() >= deadline:
                    raise CommandError(f"The database is still unavailable after {timeout:g} s: {error}") from error
                time.sleep(interval)
        self.stdout.write("The database is available.")
