from django.db import transaction
from django.utils import timezone

from bookshelf.models import OwnedWork, Reading, Watch
from catalogue.models import Movie, Work


@transaction.atomic
def reading_set(*, user, work: Work, status: str | None) -> Reading | None:
    """Set a reader's status for a work, or clear it. Moves the tracks they follow."""
    if status is None:
        Reading.objects.filter(user=user, work=work).delete()
        _advance_tracks(user=user, work=work)
        return None

    today = timezone.localdate()
    reading, _created = Reading.objects.get_or_create(
        user=user,
        work=work,
        defaults={"status": status},
    )
    reading.status = status
    if status == Reading.Status.READING and reading.started_on is None:
        reading.started_on = today
    if status == Reading.Status.FINISHED:
        reading.finished_on = today
        if reading.started_on is None:
            reading.started_on = today
    else:
        reading.finished_on = None
    reading.save()
    _advance_tracks(user=user, work=work)
    return reading


def _advance_tracks(*, user, work: Work | None = None, movie: Movie | None = None) -> None:
    from tracks.services import advance_tracks_containing

    advance_tracks_containing(user=user, work=work, movie=movie)


@transaction.atomic
def watch_set(*, user, movie: Movie, status: str | None) -> Watch | None:
    """Set a reader's status for a movie, or clear it. Moves the tracks they follow."""
    if status is None:
        Watch.objects.filter(user=user, movie=movie).delete()
        _advance_tracks(user=user, movie=movie)
        return None

    today = timezone.localdate()
    watch, _created = Watch.objects.get_or_create(
        user=user,
        movie=movie,
        defaults={"status": status},
    )
    watch.status = status
    if status == Watch.Status.WATCHING and watch.started_on is None:
        watch.started_on = today
    if status == Watch.Status.WATCHED:
        watch.finished_on = today
        if watch.started_on is None:
            watch.started_on = today
    else:
        watch.finished_on = None
    watch.save()
    _advance_tracks(user=user, movie=movie)
    return watch


@transaction.atomic
def owned_set(*, user, work: Work, owned: bool) -> bool:
    if owned:
        OwnedWork.objects.get_or_create(user=user, work=work)
        return True
    OwnedWork.objects.filter(user=user, work=work).delete()
    return False


@transaction.atomic
def import_statuses(*, user, rows: list[tuple[Work, str]], replace: bool) -> dict[str, int]:
    """Apply matched export rows. Existing statuses stay unless replace is set."""
    added = replaced = kept = 0
    for work, status in rows:
        existing = Reading.objects.filter(user=user, work=work).first()
        if existing is not None and not replace:
            kept += 1
            continue
        reading_set(user=user, work=work, status=status)
        if existing is None:
            added += 1
        else:
            replaced += 1
    return {"added": added, "replaced": replaced, "kept": kept}


@transaction.atomic
def import_watches(*, user, rows: list[tuple[Movie, str]], replace: bool) -> dict[str, int]:
    """Apply matched movie export rows. Existing statuses stay unless replace is set."""
    added = replaced = kept = 0
    for movie, status in rows:
        existing = Watch.objects.filter(user=user, movie=movie).first()
        if existing is not None and not replace:
            kept += 1
            continue
        watch_set(user=user, movie=movie, status=status)
        if existing is None:
            added += 1
        else:
            replaced += 1
    return {"added": added, "replaced": replaced, "kept": kept}
