"""Logging of the application: text with the fields on the console and JSON lines in `LOG_DIR/app.json.log`.

A line of the file:

    {"timestamp": "2026-12-31T10:15:00.123456+00:00", "level": "INFO", "logger": "apps.repositories.services",
     "message": "Repository created", "repo": "alice/web", "visibility": "PUBLIC", "owner": "alice", "user": "alice"}

To add an event, log it with the logger of the module and put the data in `extra`, with flat names:

    logger = logging.getLogger(__name__)
    logger.info("Tag deleted", extra={"repo": repo.registry_path, "tag": tag.name})

and assert it in a test:

    with self.assertLogs("apps.repositories.services", "INFO") as logs:
        delete_tag(tag)
    self.assertEqual((logs.records[0].getMessage(), logs.records[0].tag), ("Tag deleted", "v1"))

While a request is handled, every line also gets its `user`, unless the event sets one.
The conventions and the table of events are in `docs/SPECIFICATION.md` 8.1 and 8.2.
"""

import json
import logging
import logging.config
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path

LOG_FILE_NAME = "app.json.log"
REQUEST_LOGGER = "apps.core.middleware"
REJECTED_REQUESTS = ("DisallowedHost", "RequestDataTooBig", "TooManyFieldsSent", "TooManyFilesSent")

current_user = ContextVar("current_user", default=None)

SKIPPED_ATTRIBUTES = frozenset(vars(logging.makeLogRecord({}))) | {"message", "asctime", "request", "exc"}


def extra_fields(record):
    return {name: value for name, value in vars(record).items() if name not in SKIPPED_ATTRIBUTES}


class PlainFormatter(logging.Formatter):
    def formatMessage(self, record):
        in_message = ("method", "path", "status") if record.name == REQUEST_LOGGER else ()
        fields = "".join(f" {name}={value!r}" for name, value in extra_fields(record).items() if name not in in_message)
        return super().formatMessage(record) + fields


class JsonFormatter(logging.Formatter):
    def format(self, record):
        line = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for name, value in extra_fields(record).items():
            line.setdefault(name, value)
        if record.exc_info:
            line["exc"] = self.formatException(record.exc_info)
        return json.dumps(line, default=str)


class RequestUserFilter(logging.Filter):
    def filter(self, record):
        user = current_user.get()
        if user is not None and not hasattr(record, "user"):
            record.user = user
        return True


class TracebackFilter(logging.Filter):
    def filter(self, record):
        return bool(record.exc_info)


class WarningWithoutTracebackFilter(logging.Filter):
    def filter(self, record):
        record.levelno, record.levelname = logging.WARNING, "WARNING"
        record.exc_info = None
        return True


def logging_settings(log_dir=None):
    handlers = {"console": {"class": "logging.StreamHandler", "formatter": "plain", "filters": ["request_user"]}}
    if log_dir is not None:
        Path(log_dir).mkdir(parents=True, exist_ok=True)
        handlers["file"] = {
            "class": "logging.handlers.WatchedFileHandler",
            "filename": Path(log_dir) / LOG_FILE_NAME,
            "encoding": "utf-8",
            "delay": True,
            "formatter": "json",
            "filters": ["request_user"],
        }
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {
            "request_user": {"()": RequestUserFilter},
            "traceback": {"()": TracebackFilter},
            "warning_without_traceback": {"()": WarningWithoutTracebackFilter},
        },
        "formatters": {
            "plain": {"()": PlainFormatter, "format": "%(asctime)s %(levelname)s %(name)s: %(message)s"},
            "json": {"()": JsonFormatter},
        },
        "handlers": handlers,
        "root": {"handlers": list(handlers), "level": "WARNING"},
        "loggers": {
            "apps": {"level": "INFO"},
            "django": {"handlers": [], "level": "INFO"},
            "django.request": {"level": "ERROR", "filters": ["traceback"]},
            "django.server": {"handlers": ["console"], "propagate": False},
            **{f"django.security.{name}": {"filters": ["warning_without_traceback"]} for name in REJECTED_REQUESTS},
        },
    }


def configure_console_only_logging():
    logging.config.dictConfig(logging_settings())
