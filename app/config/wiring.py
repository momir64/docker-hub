import os


def settings_module(default="ON"):
    test_wiring = os.environ.get("UKS_TEST_DB", default).upper() != "OFF"
    return "config.settings.test" if test_wiring else "config.settings.prod"
