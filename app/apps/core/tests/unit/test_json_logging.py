import io
import json
import logging
import logging.config
import os
import sys
import tempfile
from contextlib import redirect_stderr
from datetime import UTC, datetime
from pathlib import Path
from unittest import skipUnless

from django.test import SimpleTestCase

from apps.core.json_logging import (
    LOG_FILE_NAME,
    JsonFormatter,
    PlainFormatter,
    RequestUserFilter,
    configure_console_only_logging,
    current_user,
    logging_settings,
)


def make_record(message="Repository created", args=(), **attributes):
    basics = {"name": "apps.repositories.services", "levelname": "INFO", "msg": message, "args": args}
    return logging.makeLogRecord(basics | attributes)


class JsonFormatterTests(SimpleTestCase):
    def line(self, record):
        text = JsonFormatter().format(record)
        self.assertEqual(len(text.splitlines()), 1)
        return json.loads(text)

    def test_standard_fields(self):
        created = datetime(2026, 12, 31, 10, 15, tzinfo=UTC).timestamp()
        self.assertEqual(
            self.line(make_record("Tag %r deleted", ("v1",), created=created)),
            {
                "timestamp": "2026-12-31T10:15:00+00:00",
                "level": "INFO",
                "logger": "apps.repositories.services",
                "message": "Tag 'v1' deleted",
            },
        )

    def test_extra_fields_are_flat(self):
        line = self.line(make_record(repo="alice/web", status=200))
        self.assertEqual((line["repo"], line["status"]), ("alice/web", 200))

    def test_extra_fields_never_replace_the_standard_ones(self):
        line = self.line(make_record(timestamp="then", level="x", logger="y", exc="z"))
        self.assertEqual((line["level"], line["logger"]), ("INFO", "apps.repositories.services"))
        self.assertNotEqual(line["timestamp"], "then")
        self.assertNotIn("exc", line)

    def test_traceback_stays_on_the_line(self):
        try:
            raise ValueError("first\nsecond")
        except ValueError:
            exc = self.line(make_record(exc_info=sys.exc_info()))["exc"]
        self.assertIn("Traceback", exc)
        self.assertIn("ValueError: first\nsecond", exc)

    def test_non_ascii_text_and_objects(self):
        line = self.line(make_record("Čačak \u2028 %s", ("☺",), folder=Path("logs")))
        self.assertEqual((line["message"], line["folder"]), ("Čačak \u2028 ☺", "logs"))

    def test_the_request_that_django_adds_is_left_out(self):
        line = self.line(make_record(request="<WSGIRequest: GET '/?token=secret'>", status_code=500))
        self.assertEqual(line["status_code"], 500)
        self.assertNotIn("request", line)


class PlainFormatterTests(SimpleTestCase):
    def line(self, **attributes):
        return PlainFormatter("%(levelname)s %(message)s").format(make_record(**attributes))

    def test_the_fields_follow_the_message_and_cannot_add_lines(self):
        self.assertEqual(
            self.line(message="Denied action", user="alice", org="a\nb"),
            "INFO Denied action user='alice' org='a\\nb'",
        )

    def test_a_request_line_does_not_repeat_its_message(self):
        fields = {"method": "GET", "path": "/", "status": 200, "user": "-"}
        line = self.line(name="apps.core.middleware", message="GET '/' 200", **fields)
        self.assertEqual(line, "INFO GET '/' 200 user='-'")


class RequestUserFilterTests(SimpleTestCase):
    def user_of(self, **attributes):
        record = make_record(**attributes)
        self.assertTrue(RequestUserFilter().filter(record))
        return getattr(record, "user", None)

    def test_adds_the_user_of_the_request_unless_the_event_has_one(self):
        self.addCleanup(current_user.reset, current_user.set("alice"))
        self.assertEqual(self.user_of(), "alice")
        self.assertEqual(self.user_of(user="bobby"), "bobby")

    def test_adds_nothing_outside_a_request(self):
        self.assertIsNone(self.user_of())


class LoggingSettingsTests(SimpleTestCase):
    def setUp(self):
        self.log_dir = Path(self.enterContext(tempfile.TemporaryDirectory())) / "logs"
        root = logging.getLogger()
        previous = root.handlers[:]

        def restore():
            for handler in root.handlers:
                handler.close()
            root.handlers = previous

        self.addCleanup(restore)

    def configure(self, apply):
        with redirect_stderr(io.StringIO()) as console:
            apply()
        return console

    def written(self):
        lines = (self.log_dir / LOG_FILE_NAME).read_text(encoding="utf-8").splitlines()
        return [(line["logger"], line["message"]) for line in map(json.loads, lines)]

    def test_two_loggers_write_two_lines_into_a_new_directory(self):
        console = self.configure(lambda: logging.config.dictConfig(logging_settings(self.log_dir)))
        logging.getLogger("apps.first").info("One")
        logging.getLogger("apps.second").warning("Two")
        self.assertEqual(self.written(), [("apps.first", "One"), ("apps.second", "Two")])
        self.assertIn("INFO apps.first: One", console.getvalue())

    def test_levels_of_other_loggers(self):
        self.configure(lambda: logging.config.dictConfig(logging_settings(self.log_dir)))
        logging.getLogger("library").info("Noise")
        logging.getLogger("library").warning("Library warning")
        self.assertEqual(self.written(), [("library", "Library warning")])

    def test_django_adds_only_the_tracebacks_of_server_errors_to_the_request_lines(self):
        self.configure(lambda: logging.config.dictConfig(logging_settings(self.log_dir)))
        logger = logging.getLogger("django.request")
        try:
            raise ValueError("broken view")
        except ValueError:
            logger.warning("Forbidden", exc_info=True)
            logger.error("Internal Server Error", exc_info=True)
        logger.error("Not Implemented")
        self.assertEqual(self.written(), [("django.request", "Internal Server Error")])

    def test_lines_of_a_request_get_its_user_in_the_file_and_on_the_console(self):
        console = self.configure(lambda: logging.config.dictConfig(logging_settings(self.log_dir)))
        self.addCleanup(current_user.reset, current_user.set("alice"))
        logging.getLogger("apps.first").info("One", extra={"repo": "alice/web"})
        line = json.loads((self.log_dir / LOG_FILE_NAME).read_text(encoding="utf-8"))
        self.assertEqual(line["user"], "alice")
        self.assertIn("apps.first: One repo='alice/web' user='alice'", console.getvalue())

    def test_django_has_no_handlers_of_its_own(self):
        self.configure(lambda: logging.config.dictConfig(logging_settings(self.log_dir)))
        self.assertEqual(logging.getLogger("django").handlers, [])

    def test_the_lines_of_runserver_stay_on_the_console(self):
        console = self.configure(lambda: logging.config.dictConfig(logging_settings(self.log_dir)))
        logging.getLogger("django.server").info('"GET /?token=secret HTTP/1.1" 200')
        self.assertIn("token=secret", console.getvalue())
        self.assertFalse((self.log_dir / LOG_FILE_NAME).exists())

    def test_the_file_is_opened_only_for_the_first_line(self):
        self.configure(lambda: logging.config.dictConfig(logging_settings(self.log_dir)))
        self.assertFalse((self.log_dir / LOG_FILE_NAME).exists())
        logging.getLogger("apps.first").info("One")
        self.assertTrue((self.log_dir / LOG_FILE_NAME).exists())

    @skipUnless(os.name == "posix", "Windows cannot rename an open file")
    def test_a_moved_file_is_opened_again(self):
        self.configure(lambda: logging.config.dictConfig(logging_settings(self.log_dir)))
        logging.getLogger("apps.first").info("One")
        (self.log_dir / LOG_FILE_NAME).rename(self.log_dir / "app.json.log.1")
        logging.getLogger("apps.first").info("Two")
        self.assertEqual(self.written(), [("apps.first", "Two")])

    def test_console_only_for_the_log_shipper(self):
        console = self.configure(configure_console_only_logging)
        logging.getLogger("apps.analytics").info("Shipped")
        self.assertEqual([type(handler) for handler in logging.getLogger().handlers], [logging.StreamHandler])
        self.assertIn("Shipped", console.getvalue())
