#!/usr/bin/env python
import os
import sys


def main():
    test_wiring = os.environ.get("UKS_TEST_DB", "ON").upper() != "OFF"
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.test" if test_wiring else "config.settings.prod")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
