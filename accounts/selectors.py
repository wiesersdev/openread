from django.db.models import Prefetch, Q

from accounts.models import User
from bookshelf.models import Reading, Watch
from catalogue.selectors import present_movie, present_work, works_for_cards
from reflections.models import Reflection
from tracks.models import Track, TrackFollow, TrackStop
from tracks.selectors import can_view_track


def profile_for(*, handle: str) -> User | None:
    return User.objects.filter(handle=handle, is_active=True).first()


def public_shelves(*, user: User, languages: list[str] | None = None) -> dict[str, list]:
    """Books and movies other readers are allowed to see: in progress and finished."""
    languages = languages or []
    rows = list(
        Reading.objects.filter(
            user=user,
            status__in=[Reading.Status.READING, Reading.Status.FINISHED],
        ).order_by("-updated_at")
    )
    works = {work.id: work for work in works_for_cards(languages).filter(id__in=[row.work_id for row in rows])}
    watches = list(
        Watch.objects.filter(
            user=user,
            status__in=[Watch.Status.WATCHING, Watch.Status.WATCHED],
        )
        .select_related("movie")
        .order_by("-updated_at")
    )
    shelves = {"reading": [], "finished": []}
    mixed = {"reading": [], "finished": []}
    for row in rows:
        work = works.get(row.work_id)
        if work is None:
            continue
        key = "reading" if row.status == Reading.Status.READING else "finished"
        mixed[key].append((row.updated_at, present_work(work, languages=languages)))
    for row in watches:
        key = "reading" if row.status == Watch.Status.WATCHING else "finished"
        mixed[key].append((row.updated_at, present_movie(row.movie)))
    for key, items in mixed.items():
        shelves[key] = [card for _when, card in sorted(items, key=lambda item: item[0], reverse=True)]
    return shelves


def public_tracks(*, user: User) -> dict[str, list]:
    follows = (
        TrackFollow.objects.filter(
            user=user,
            state__in=[TrackFollow.State.FOLLOWING, TrackFollow.State.COMPLETED],
            track__retired_at__isnull=True,
        )
        .filter(Q(track__owner__isnull=True) | Q(track__is_public=True))
        .select_related("track")
        .order_by("track__position", "track__title")
    )
    own = Track.objects.filter(owner=user, is_public=True, retired_at__isnull=True).order_by("-created_at")
    return {
        "following": [row.track for row in follows if row.state == TrackFollow.State.FOLLOWING],
        "completed": [row.track for row in follows if row.state == TrackFollow.State.COMPLETED],
        "own": list(own),
    }


def known_tracks(*, user: User, viewer=None) -> tuple[list[dict], int]:
    """Tracks they follow or finished, and any they've finished at least three stops of."""
    finished = set(Reading.objects.filter(user=user, status=Reading.Status.FINISHED).values_list("work_id", flat=True))
    watched = set(Watch.objects.filter(user=user, status=Watch.Status.WATCHED).values_list("movie_id", flat=True))
    follows = {
        row.track_id: row.state
        for row in TrackFollow.objects.filter(
            user=user,
            state__in=[TrackFollow.State.FOLLOWING, TrackFollow.State.COMPLETED],
        )
    }
    listed = Q(retired_at__isnull=True) & (Q(owner__isnull=True) | Q(is_public=True))
    tracks = Track.objects.filter(Q(pk__in=follows) | listed).prefetch_related(
        Prefetch("stops", queryset=TrackStop.objects.order_by("position"))
    )
    rank = {TrackFollow.State.COMPLETED: 2, TrackFollow.State.FOLLOWING: 1}
    rows = []
    for track in tracks:
        if track.retired_at and track.id not in follows:
            continue
        if not can_view_track(track=track, user=viewer):
            continue
        stops = list(track.stops.all())
        total = len(stops)
        if total == 0:
            continue
        count = sum(
            1
            for stop in stops
            if (stop.work_id and stop.work_id in finished) or (stop.movie_id and stop.movie_id in watched)
        )
        kept = follows.get(track.id)
        if kept is None and count < 3:
            continue
        rows.append(
            {
                "track": track,
                "kept": kept,
                "count": count,
                "total": total,
                "percent": 100 if kept == TrackFollow.State.COMPLETED else round(100 * count / total),
            }
        )
    rows.sort(key=lambda row: (rank.get(row["kept"], 0), row["count"] / row["total"]), reverse=True)
    finished_tracks = sum(
        1 for row in rows if row["kept"] == TrackFollow.State.COMPLETED or row["count"] == row["total"]
    )
    return rows[:6], finished_tracks


def public_reflections(*, user: User):
    return (
        Reflection.objects.filter(user=user, status=Reflection.Status.PUBLISHED)
        .select_related("work")
        .order_by("-written_on", "-created_at")
    )
