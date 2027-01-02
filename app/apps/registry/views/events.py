import hmac
import json
import logging
from dataclasses import dataclass
from datetime import datetime

from django.conf import settings
from django.http import JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt

from apps.registry.exceptions import RegistryError, RegistryUnavailable
from apps.registry.sync import create_pushed_repository, find_repository, sync_repository

logger = logging.getLogger(__name__)

RECEIVED_MESSAGES = {"push": "Push event received", "delete": "Delete event received"}


@dataclass(frozen=True)
class Event:
    action: str
    path: str
    tag: str
    username: str
    time: datetime | None


@method_decorator(csrf_exempt, name="dispatch")
class EventsView(View):
    """Receives the notifications of the registry, which sends one again until the answer is a success."""

    http_method_names = ["post"]

    def post(self, request):
        if not _has_valid_token(request):
            logger.warning("Bad events token")
            return JsonResponse({"details": "Wrong token."}, status=401)
        try:
            events = _read_events(request.body)
        except (ValueError, TypeError, KeyError, AttributeError):
            logger.warning("Malformed registry events")
            return JsonResponse({"details": "Malformed events."}, status=400)

        by_path = {}
        for event in events:
            logger.info(
                RECEIVED_MESSAGES[event.action],
                extra={"repo": event.path, "tag": event.tag, "user": event.username},
            )
            by_path.setdefault(event.path, []).append(event)
        try:
            for path, repository_events in by_path.items():
                _sync(path, repository_events)
        except RegistryUnavailable:
            return JsonResponse({"details": "The registry is unavailable."}, status=503)
        return JsonResponse({})


def _has_valid_token(request):
    # Without a configured token nobody gets in.
    if not settings.REGISTRY_EVENTS_TOKEN:
        return False
    expected = f"Bearer {settings.REGISTRY_EVENTS_TOKEN}"
    return hmac.compare_digest(request.headers.get("Authorization", "").encode(), expected.encode())


def _read_events(body):
    """The push and delete events. The media type is not checked, delete events have none."""
    return [
        Event(
            action=event["action"],
            path=event["target"]["repository"],
            tag=event["target"].get("tag", ""),
            username=(event.get("actor") or {}).get("name", ""),
            time=_read_time(event.get("timestamp")),
        )
        for event in json.loads(body)["events"]
        if event["action"] in RECEIVED_MESSAGES
    ]


def _read_time(text):
    time = parse_datetime(text) if text else None
    return time if time and timezone.is_aware(time) else None


def _sync(path, events):
    repo = find_repository(path)
    pushes = [event for event in events if event.action == "push"]
    if repo is None and pushes:
        repo = create_pushed_repository(path, pushes[-1].username)
    if repo is None:
        logger.warning("Unknown repository in registry event", extra={"repo": path})
        return
    try:
        sync_repository(repo, event_time=max((event.time for event in events if event.time), default=None))
    except RegistryUnavailable:
        raise
    except RegistryError:
        # Already logged. The same answer would come again, and a repeated event holds up all later ones.
        return
