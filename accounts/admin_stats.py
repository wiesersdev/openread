"""Reader counts and the lists used to monitor accounts."""

from datetime import timedelta

from django.db.models import Count, Q, QuerySet
from django.utils import timezone

from accounts.models import User

PAGE_SIZE = 50

READER_FILTERS = {
    "new": "Joined in the last 7 days",
    "recent": "Signed in during the last 30 days",
    "never": "Never signed in",
    "setup": "Still setting up",
    "quiet": "No shelf or track activity",
    "inactive": "Inactive accounts",
    "admins": "Admins",
}


def readers_queryset() -> QuerySet[User]:
    return User.objects.annotate(
        reading_count=Count("readings", distinct=True),
        watch_count=Count("watches", distinct=True),
        follow_count=Count("track_follows", distinct=True),
        track_count=Count("tracks", distinct=True),
        reflection_count=Count("reflections", distinct=True),
        suggestion_count=Count("suggestions", distinct=True),
    ).order_by("-created_at", "email")


def readers_for_filter(name: str) -> QuerySet[User]:
    readers = readers_queryset()
    now = timezone.now()
    if name == "new":
        return readers.filter(created_at__gte=now - timedelta(days=7))
    if name == "recent":
        return readers.filter(last_login__gte=now - timedelta(days=30))
    if name == "never":
        return readers.filter(last_login__isnull=True)
    if name == "setup":
        return readers.exclude(welcome=User.Welcome.DONE)
    if name == "quiet":
        return readers.filter(
            reading_count=0,
            watch_count=0,
            follow_count=0,
            track_count=0,
            reflection_count=0,
        )
    if name == "inactive":
        return readers.filter(is_active=False)
    if name == "admins":
        return readers.filter(role=User.Role.ADMIN)
    raise KeyError(name)


def search_readers(queryset: QuerySet[User], query: str) -> QuerySet[User]:
    query = query.strip()
    if not query:
        return queryset
    return queryset.filter(Q(name__icontains=query) | Q(email__icontains=query) | Q(handle__icontains=query))


def reader_flags(user: User) -> list[str]:
    flags = []
    if not user.is_active:
        flags.append("Inactive")
    if user.role == User.Role.ADMIN:
        flags.append("Admin")
    if user.welcome != User.Welcome.DONE:
        flags.append("Setting up")
    if user.last_login is None:
        flags.append("Never signed in")
    if (
        getattr(user, "reading_count", 0) == 0
        and getattr(user, "watch_count", 0) == 0
        and getattr(user, "follow_count", 0) == 0
        and getattr(user, "track_count", 0) == 0
    ):
        flags.append("No activity")
    return flags


def reader_stats() -> dict:
    readers = User.objects.all()
    now = timezone.now()
    with_shelf = readers.filter(Q(readings__isnull=False) | Q(watches__isnull=False)).distinct().count()
    with_tracks = readers.filter(Q(track_follows__isnull=False) | Q(tracks__isnull=False)).distinct().count()
    return {
        "readers": readers.count(),
        "active": readers.filter(is_active=True).count(),
        "admins": readers.filter(role=User.Role.ADMIN).count(),
        "joined_7d": readers.filter(created_at__gte=now - timedelta(days=7)).count(),
        "joined_30d": readers.filter(created_at__gte=now - timedelta(days=30)).count(),
        "signed_in_7d": readers.filter(last_login__gte=now - timedelta(days=7)).count(),
        "signed_in_30d": readers.filter(last_login__gte=now - timedelta(days=30)).count(),
        "never_signed_in": readers.filter(last_login__isnull=True).count(),
        "setting_up": readers.exclude(welcome=User.Welcome.DONE).count(),
        "inactive": readers.filter(is_active=False).count(),
        "with_shelf": with_shelf,
        "with_tracks": with_tracks,
        "with_reflections": readers.filter(reflections__isnull=False).distinct().count(),
        "filters": [
            {"key": key, "label": label, "count": readers_for_filter(key).count()}
            for key, label in READER_FILTERS.items()
        ],
        "recent": list(readers_queryset()[:8]),
    }
